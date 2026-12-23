# MCP Setup Guide — Twiggy Genie

## Endpoint
- **URL**: `http://localhost:8000/mcp` (or `<YOUR_BACKEND_URL>/mcp`)
- **Transport**: Streamable HTTP (`mcp` Python SDK)
- **Authentication**: `Authorization: Bearer <JWT_TOKEN>`

## Exposed Tools (8)
1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

## Minting a Token
```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

## Claude Desktop / Cursor Configuration
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_JWT_TOKEN>"
      }
    }
  }
}
```
