/** @type {import('next').NextConfig} */
// Permite aislar la compilación del recorrido UI de un servidor de desarrollo abierto.
// El rewrite `/api/*` permite acceder desde el celular por un único túnel HTTPS (mismo origen,
// sin Mixed Content ni CORS) conservando el comportamiento local en 127.0.0.1.
const backendUrl = process.env.LA_HERENCIA_BACKEND_URL || "http://127.0.0.1:8000";

const nextConfig = {
  distDir: process.env.NEXT_DIST_DIR || ".next",
  // 22/12/2026: el proxy cortaba a los 30 s las grabaciones largas (recuento de insumos desde el celular) y el
  // usuario veía «internal error» aunque el backend terminara de grabar.
  experimental: { proxyTimeout: 300_000 },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
