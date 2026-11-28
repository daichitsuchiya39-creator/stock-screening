import path from "node:path";
import type { NextConfig } from "next";

// 開発サーバーに同じLAN内の端末(スマホ実機など)から接続できるようにする。
// 開発時のみ有効で、本番ビルドには影響しない。追加したいホストは DEV_ALLOWED_ORIGINS(カンマ区切り)で指定。
const devOrigins = [
  "192.168.*.*",
  "10.*.*.*",
  "*.local",
  ...(process.env.DEV_ALLOWED_ORIGINS ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean),
];

const nextConfig: NextConfig = {
  allowedDevOrigins: devOrigins,
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    // ホーム直下の package-lock.json をワークスペースルートと誤認しないよう固定
    root: path.join(__dirname),
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
