import icons from '../../packaging/icons.json';
import { cacheLookup, cacheStore } from './cache.js';
import { methodNotAllowed, notFound, serviceUnavailable } from './responses.js';
import type { Env } from './types.js';

const BROWSER_CACHE = 'public, max-age=604800';
const EDGE_CACHE = 'public, max-age=86400';

export async function serveIcon(path: string, request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
  if (request.method !== 'GET' && request.method !== 'HEAD') return methodNotAllowed();
  const name = /^\/icons\/([a-z0-9][a-z0-9+.-]{0,62})\.png$/.exec(path)?.[1];
  if (!name || !Object.hasOwn(icons, name)) return notFound();
  const key = `icons/${name}.png`;
  let response = await cacheLookup(key).catch(() => null);
  if (!response) {
    try {
      const object = await env.BUCKET.get(key);
      if (!object) return notFound();
      if (object.size > 65536 || object.httpMetadata?.contentType !== 'image/png') return serviceUnavailable();
      response = new Response(object.body, { headers: {
        'Content-Type': 'image/png',
        'Content-Length': String(object.size),
        'Content-Security-Policy': "default-src 'none'; sandbox",
        'X-Content-Type-Options': 'nosniff',
        'ETag': object.httpEtag,
      } });
      ctx.waitUntil(cacheStore(key, response.clone(), EDGE_CACHE));
    } catch {
      return serviceUnavailable();
    }
  }
  const headers = new Headers(response.headers);
  headers.set('Cache-Control', BROWSER_CACHE);
  const etag = headers.get('ETag');
  if (etag && request.headers.get('If-None-Match') === etag) {
    return new Response(null, { status: 304, headers });
  }
  return new Response(request.method === 'HEAD' ? null : response.body, { headers });
}
