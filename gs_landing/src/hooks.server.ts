import type { Handle } from '@sveltejs/kit';

export const handle: Handle = async ({ event, resolve }) => {
	if (event.request.method === 'GET' || event.request.method === 'HEAD') {
		const { pathname } = event.url;
		if (pathname === '/index.html' || pathname === '/cookies') {
			const { search } = event.url;
			const location = pathname === '/cookies' ? `/privacy${search}#cookies` : `/${search}`;
			return new Response(null, { status: 308, headers: { Location: location } });
		}
	}

	try {
		return await resolve(event);
	} catch (e) {
		if (e instanceof URIError) {
			return new Response('Bad Request', { status: 400 });
		}
		throw e;
	}
};
