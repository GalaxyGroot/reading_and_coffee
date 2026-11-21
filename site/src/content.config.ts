import { defineCollection, z } from "astro:content";
import { glob } from "astro/loaders";
import { pathToFileURL } from "node:url";
import { contentDir, issuesDir, fullEdition } from "./lib/paths.mjs";

const articles = defineCollection({
  // Dot-directories (e.g. `.slug.old` aside dirs) are ignored.
  loader: glob({
    pattern: ["*/*/index.md", "!**/.*/**"],
    base: pathToFileURL(contentDir + "/"),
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

// Full Text Edition source. The loader matches nothing unless SITE_FULL_EDITION=true,
// so the raw issue text is never even read in a default build.
const full = defineCollection({
  loader: glob({
    pattern: fullEdition ? ["*/full.md", "!**/.*/**"] : ["__disabled__/__disabled__.md"],
    base: pathToFileURL(issuesDir + "/"),
    generateId: ({ entry }) => entry.replace(/\/full\.md$/, ""),
  }),
  schema: z.object({}).passthrough(),
});

export const collections = { articles, full };
