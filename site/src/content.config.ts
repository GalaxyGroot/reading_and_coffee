import { defineCollection, z } from "astro:content";
import { glob } from "astro/loaders";

const articles = defineCollection({
  // Dot-directories (e.g. `.slug.old` aside dirs) are ignored.
  loader: glob({
    pattern: ["*/*/index.md", "!**/.*/**"],
    base: "../content",
    generateId: ({ entry }) => entry.replace(/\/index\.md$/, ""),
  }),
  schema: z.object({
    title: z.string(),
    section: z.string(),
    issue_date: z.coerce.string(),
    id: z.string(),
    source: z.string().optional(),
  }),
});

export const collections = { articles };
