/**
 * Fetch composition for the private APT repository gateway.
 *
 * The order of operations is the security contract: the credential secret is
 * validated, then the request is authenticated, and only then may the release
 * pointer, the cache or the bucket be touched. A rejected request therefore
 * reveals nothing about whether an object exists. The exact root path is the
 * single public exception: it is answered before any of this runs, and it
 * reads only the published release metadata, never the credential secret. The
 * public browser assets are the second exception: they are plain files this
 * Worker serves itself, and they never reach the bucket either. Between the
 * public exceptions and the credential work, a valid artifact GET or HEAD that
 * carries a trusted client address passes the per-IP request budgets; an
 * exhausted budget answers `429` without touching any of the above.
 */
import { challengeHeaders, isAuthorized, parseCredentialConfig, resolveAuthMode } from './auth.js';
import { cacheLookup, cacheStore, isCacheableBody, shouldBypassCache, toClientResponse } from './cache.js';
import { handleRoot } from './homepage.js';
import { serveIcon } from './icons.js';
import { serveObject } from './objects.js';
import {
  classifyPath,
  parsePointer,
  resolveDirectPath,
  resolveReleasePath,
} from './paths.js';
import { exceededRule } from './rate-limit.js';
import {
  cacheControlFor,
  methodNotAllowed,
  notFound,
  serviceUnavailable,
  tooManyRequests,
  unauthorized,
} from './responses.js';
import { recordLimit, recordRequest } from './telemetry.js';
import { POINTER_KEY } from './types.js';
import type { ClassifiedPath } from './paths.js';
import type { Env, ResolvedObject } from './types.js';

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const response = await handleRequest(request, env, ctx);
    // The counters see the response the client receives, so a request that was
    // refused is never counted as a visit or a download.
    recordRequest(env, request, response);
    return response;
  },
};

/**
 * The request routing of the gateway, unchanged.
 *
 * The order of the operations is the security contract and is kept exactly as
 * it was: the credential secret is validated, then the request is
 * authenticated, and only then may the release pointer, the cache or the
 * bucket be touched.
 */
async function handleRequest(
  request: Request,
  env: Env,
  ctx: ExecutionContext,
): Promise<Response> {
  const asset = await serveAsset(request, env);
  if (asset !== null) return asset;

  const path = new URL(request.url).pathname;
  if (path.startsWith('/icons/')) return serveIcon(path, request, env, ctx);
  const classified = path === '/' ? 'home' : classifyPath(path);
  const artifactMethod = request.method === 'GET' || request.method === 'HEAD';
  if (artifactMethod && classified !== null) {
    const rule = await exceededRule(env, request, classified);
    if (rule !== null) {
      recordLimit(env, rule);
      return tooManyRequests(request.method);
    }
  }
  if (classified === 'home') return (await handleRoot(request, env)) ?? notFound();

  const authMode = resolveAuthMode(env.AUTH_REQUIRED);
  if (!authMode.ok) return serviceUnavailable();

  if (authMode.mode === 'required') {
    const config = parseCredentialConfig(env.CREDENTIALS);
    if (!config.ok) return serviceUnavailable();

    if (!(await isAuthorized(request.headers.get('authorization'), config.credentials))) {
      return unauthorized(challengeHeaders());
    }
  }
  if (!artifactMethod) {
    return methodNotAllowed();
  }

  if (classified === null) return notFound();

  const target = await resolveTarget(env, classified);
  if (!target.ok) {
    return target.reason === 'absent' ? notFound() : serviceUnavailable();
  }
  const resolved = target.object;

  const cacheControl = cacheControlFor(resolved.immutable);
  const mayUseCache = resolved.immutable && request.method === 'GET';
  const bypassCache = shouldBypassCache(request);

  if (mayUseCache && !bypassCache) {
    const cached = await cacheLookup(resolved.key);
    if (cached !== null) return toClientResponse(cached, cacheControl);
  }

  const response = await serveObject(env, request, resolved);
  if (mayUseCache && isCacheableBody(response)) {
    ctx.waitUntil(cacheStore(resolved.key, response.clone()));
  }
  return response;
}

/** Prefix the public browser assets are served under. */
const ASSET_PREFIX = '/assets/';

/**
 * One flat asset file name.
 *
 * The name must be a single path segment of safe characters that ends in the
 * extension of a script or a stylesheet. Everything else — a nested path, a
 * hidden file, a source map, a JSON document, an HTML page — is refused, so
 * the asset server only ever sees one name it produced itself.
 */
const ASSET_NAME = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\.(?:js|css)$/;

/**
 * Serves a public browser asset, or returns `null` for any other path.
 *
 * The assets are public by design: they carry the page's own code and styles
 * and no repository content. The Worker runs first, so it decides what is
 * servable: only a safe flat name is read from the asset binding, and the
 * prefix is stripped before the read, so no path can escape the directory.
 */
async function serveAsset(request: Request, env: Env): Promise<Response | null> {
  const url = new URL(request.url);
  if (!url.pathname.startsWith(ASSET_PREFIX)) return null;
  if (request.method !== 'GET' && request.method !== 'HEAD') return methodNotAllowed();

  const name = url.pathname.slice(ASSET_PREFIX.length);
  if (!ASSET_NAME.test(name)) return notFound();

  const binding = env.ASSETS;
  if (binding === undefined || typeof binding.fetch !== 'function') return notFound();

  const response = await binding.fetch(
    new Request(new URL(`/${name}`, url), { method: request.method }),
  );
  if (!response.ok) return notFound();

  const headers = new Headers(response.headers);
  headers.set('X-Content-Type-Options', 'nosniff');
  return new Response(request.method === 'HEAD' ? null : response.body, {
    status: response.status,
    headers,
  });
}

/** A classified path resolved to a single object, or the reason it cannot be. */
type Target =
  | { readonly ok: true; readonly object: ResolvedObject }
  | { readonly ok: false; readonly reason: 'absent' | 'unavailable' };

/**
 * Turns a classified path into an object key.
 *
 * `absent` means nothing is published yet; `unavailable` means the release
 * pointer exists but does not select a complete release.
 */
async function resolveTarget(env: Env, classified: ClassifiedPath): Promise<Target> {
  if (!classified.releaseRelative) {
    return { ok: true, object: resolveDirectPath(classified) };
  }

  const pointer = await env.BUCKET.get(POINTER_KEY);
  if (pointer === null) return { ok: false, reason: 'absent' };
  const parsed = parsePointer(await pointer.text());
  if (!parsed.ok) return { ok: false, reason: 'unavailable' };

  const resolved = resolveReleasePath(classified, parsed.releaseId);
  return resolved === null
    ? { ok: false, reason: 'unavailable' }
    : { ok: true, object: resolved };
}
