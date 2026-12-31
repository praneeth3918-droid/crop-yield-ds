# Ark UI Reference (`chakra-ui/ark`)

- **Repository:** https://github.com/chakra-ui/ark
- **Docs:** https://ark-ui.com
- **Full AI index (local snapshot):** [ark-ui-llms.txt](./ark-ui-llms.txt)
- **Framework-specific `llms.txt` endpoints:**
  - React: `https://ark-ui.com/llms-react.txt`
  - Vue: `https://ark-ui.com/llms-vue.txt`
  - Svelte: `https://ark-ui.com/llms-svelte.txt`
  - Solid: `https://ark-ui.com/llms-solid.txt`
  - Single page markdown: `https://ark-ui.com/llms.txt/{slug}` (add `?framework=vue|svelte|solid` as needed)

## Type

Ark UI is a **headless, unstyled, accessible UI component library** (built on [Zag.js](https://zagjs.com) state machines) rather than an agent skill.

Install the package matching the project's frontend framework when building the UI:

```bash
npm install @ark-ui/react   # React
npm install @ark-ui/vue     # Vue
npm install @ark-ui/solid   # Solid
npm install @ark-ui/svelte  # Svelte
```

## Optional MCP Server

Ark UI publishes an official MCP server (`@ark-ui/mcp`, source at `packages/mcp` in `chakra-ui/ark`):

```json
{
  "mcpServers": {
    "ark-ui": {
      "command": "npx",
      "args": ["-y", "@ark-ui/mcp"]
    }
  }
}
```

Tools provided: `list_components`, `list_examples`, `get_example`, `get_component_props`, `styling_guide`, `search_docs`, `get_docs`.
