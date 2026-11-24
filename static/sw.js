self.addEventListener('install', (e) => {
  self.skipWaiting();
});
self.addEventListener('fetch', (e) => {
  // Abhi kuch cache nahi kar rahe, bas install ho jaye
});
