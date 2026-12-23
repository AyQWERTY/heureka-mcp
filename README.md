# heureka-mcp

Search products, read specifications and reviews, and compare shop prices on Heureka, a Czech and Slovak price comparison site.

This MCP server connects your MCP client to [Heureka](https://www.heureka.cz).

## Tools

- `search_products`: search Czech (CZK) or Slovak (EUR) shops, and sort by relevance, price or number of reviews. The results mark paid ads.
- `get_product_details`: read the specifications, the description, Heureka's summary of customer reviews, links to manuals, and the other variants of a product with their prices.
- `get_product_reviews`: read what customers wrote, with their ratings, pros and cons.
- `get_shop_offers`: compare the offers for one product by price, delivery cost, availability and shop rating. Each offer has the shop's own name for the item, so you can spot a different pack size or variant. The results mark the offers that Heureka lists as pay-per-click.

The [tool reference](https://ayqwerty.github.io/heureka-mcp/) lists every parameter, with its allowed values and limits.

## Install

You need [uv](https://docs.astral.sh/uv/) and [Git](https://git-scm.com/). Add the server to your MCP client configuration:

```json
{
  "mcpServers": {
    "heureka": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/AyQWERTY/heureka-mcp", "heureka-mcp"]
    }
  }
}
```

The format of this file can differ between MCP clients. In Zed, the key is `context_servers` instead of `mcpServers`.

To update, restart the server in your client.

## Limits

- The server sends its requests the way Chrome does, because Heureka often refuses other clients. Heureka can still refuse. If it refuses a product page, you get the link, so you can open the page in a browser.
- The list of offers is partial. A product page holds only some of the offers, so a cheaper one can be missing.
- The list of reviews is partial too. A product page holds only the latest reviews and a selection of others.
- Some search results are offers of a single shop without a page on Heureka. They have a price and a shop name, but no link.
- The server depends on how the Heureka website works, so a change there can break it.

This project is not affiliated with Heureka.
