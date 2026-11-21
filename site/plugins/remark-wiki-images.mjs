// Turn Obsidian embeds ![[attachments/x.png]] into normal image nodes.
// URLs stay relative; article pages end in "/", so they resolve to /<id>/attachments/x.png.
const WIKI = /!\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]/g;

function walk(node) {
  if (!node.children) return;
  const next = [];
  for (const child of node.children) {
    if (child.type === "text" && child.value.includes("![[")) {
      let last = 0;
      for (const m of child.value.matchAll(WIKI)) {
        if (m.index > last) next.push({ type: "text", value: child.value.slice(last, m.index) });
        next.push({ type: "image", url: m[1].trim(), alt: "", title: null });
        last = m.index + m[0].length;
      }
      if (last < child.value.length) next.push({ type: "text", value: child.value.slice(last) });
    } else {
      walk(child);
      next.push(child);
    }
  }
  node.children = next;
}

export default function remarkWikiImages() {
  return (tree) => walk(tree);
}
