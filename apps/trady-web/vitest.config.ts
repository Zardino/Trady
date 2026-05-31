import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// Test puri (logica/format), nessun DOM richiesto. L'alias "@" rispecchia
// tsconfig (@/* -> ./src/*) cosi' i test importano come i moduli dell'app.
export default defineConfig({
  test: {
    environment: "node",
    include: ["src/**/*.{test,spec}.ts"],
  },
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
});
