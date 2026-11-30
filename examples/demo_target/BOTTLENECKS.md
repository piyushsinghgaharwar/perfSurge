# Demo target: planted problems (spoilers)

The demo target is deliberately flawed so perfSurge has real issues to find. Try to find them with
perfSurge before reading this. Each one maps to a case study we'll write as the tool matures.

| # | Where | Problem | Symptom under load | What should catch it |
|---|-------|---------|--------------------|----------------------|
| 1 | `GET /reports/daily` | Blocking `time.sleep` inside an `async` handler | **Every** endpoint's latency spikes while a report runs, because the event loop is blocked | Latency correlation across endpoints; a profiler shows the main thread in `sleep` |
| 2 | `find_product` | O(n) linear scan over 20k products for every lookup | CPU-bound; p99 grows with catalog size and concurrency | Flame graph; per-endpoint latency breakdown |
| 3 | `GET /products?q=` | Full scan + sort on every search, no index | Throughput plateaus early; CPU saturated | Breakpoint test; USE metrics |
| 4 | `checkout` | One global lock held across simulated payment calls (5 ms per line item) | Throughput capped at ~200 line items/s regardless of load; queueing latency | Little's Law vs observed concurrency; latency grows while RPS stays flat |
| 5 | Sessions/carts/orders | Unbounded in-memory dicts, never evicted | Memory grows linearly during soak tests | Soak template + memory monitoring |
| 6 | `PUT /chaos` | Injected latency / 503s | Error-rate and latency thresholds breached | Thresholds, SLO burn-rate view |

Dynamic values that the **correlation engine** must discover automatically:

- `access_token` (JSON body of `/auth/login`) → `Authorization: Bearer …`
- `X-CSRF-Token` (response header of `/auth/login`) → request header on checkout
- `cart_id` (JSON body of `POST /carts`) → URL path segment
- `order_id` (JSON body of checkout) → URL path segment
