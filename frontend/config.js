// Use the local API during development and the hosted API everywhere else.
// This file is sent to every visitor, so never put secrets here.
const isLocal = ['localhost', '127.0.0.1'].includes(window.location.hostname);

window.DEVMIND_CONFIG = {
  API_BASE_URL: isLocal ? 'http://127.0.0.1:8000' : 'https://devmind-ai-api-e7b8.onrender.com'
};
