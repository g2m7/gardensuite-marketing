const path = require('node:path');

// Start script for PM2 to wrap the SvelteKit ESM build
// Defaults to port 3005 if not specified
try {
	process.loadEnvFile?.(path.join(__dirname, '.env'));
} catch (err) {
	if (err?.code !== 'ENOENT') {
		console.error('Failed to load .env file:', err);
	}
}

process.env.PORT = process.env.PORT || '3005';
process.env.NODE_ENV = process.env.NODE_ENV || 'production';

import('./build/index.js').catch((err) => {
	console.error('Failed to load SvelteKit app:', err);
	process.exit(1);
});
