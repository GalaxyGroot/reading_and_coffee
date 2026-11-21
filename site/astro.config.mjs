import { defineConfig } from "astro/config";
import remarkWikiImages from "./plugins/remark-wiki-images.mjs";

// Relative images (rewritten from ![[attachments/x]] by the plugin) are resolved
// against the article and emitted into dist/_astro by Astro's image pipeline.
export default defineConfig({
  markdown: { remarkPlugins: [remarkWikiImages] },
});
