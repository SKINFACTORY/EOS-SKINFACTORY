import type { NextConfig } from "next";

// Sin outputFileTracingRoot: con la raíz en la carpeta padre, Next anida
// server.js en .next/standalone/<carpeta>/ y la imagen Docker no lo encuentra.
const nextConfig: NextConfig = {
  output: "standalone",
};

export default nextConfig;
