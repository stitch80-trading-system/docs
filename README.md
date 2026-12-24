# Trading System Documentation

> [!WARNING]
> **Portfolio project. Not for real trading.**
> This repository is part of a trading system built as a systems-engineering example.
> It is not financial advice and must not be used to trade real money. The strategy it
> implements was reviewed and **failed** its own pre-registered test
> ([review](https://github.com/stitch80-trading-system/docs/blob/main/reports/2026-12-22-ema-wave-go-no-go-review.md)).
> The system only generates signals; it contains no order-execution code. It is provided
> as is, with no warranty, and the author accepts no liability for any use of it.

## What this is

A trading-signal system built as a systems-engineering example: exchange market data goes through Kafka into a Kotlin / Kafka Streams engine that computes indicators and emits signals, with TimescaleDB, a Python trade simulator, a chart viewer and Telegram delivery around it. The strategy it implements, EMA Wave, failed a pre-registered test on 2026-12-22 and has no demonstrated edge; [the case study](case-study-ema-wave-stop.md) describes how that was found.

This repository holds the documentation for all the repositories of the system.

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        BN["Binance<br/>WebSocket and REST"]
        HL["Hyperliquid<br/>WebSocket and REST"]
        YF["Yahoo Finance<br/>daily bars"]
    end

    subgraph Ingestion
        PR["Kafka producers"]
        LD["Historical loaders"]
        DD["data-downloader"]
    end

    subgraph Kafka
        RAW[["raw.&lt;exchange&gt;.klines.*"]]
        HIST[["hist.&lt;exchange&gt;.klines.*"]]
        PROXY[["proxy.yahoo.klines.*"]]
        ENR[["enriched.klines<br/>enriched.klines.backtest"]]
        SIG[["signals"]]
        CFG[["config.instruments"]]
    end

    REG[("Instrument registry<br/>tables in TimescaleDB")]
    ENG["trading-data-processing-core<br/>Kafka Streams"]
    CON["Kafka Connect<br/>JDBC sink"]
    TS[("TimescaleDB")]
    BA["backtest-analyzer"]
    FE["trading-frontend"]
    NS["notification-service"]
    TG["Telegram"]

    BN --> PR
    HL --> PR
    BN --> LD
    HL --> LD
    YF --> DD
    PR --> RAW
    LD --> HIST
    DD --> PROXY
    RAW --> ENG
    HIST --> ENG
    PROXY --> ENG
    REG -->|publisher in devops| CFG
    CFG -.->|off by default| ENG
    ENG --> ENR
    ENG --> SIG
    ENR --> CON --> TS
    TS -->|exports| BA
    BA -->|results via devops scripts| TS
    TS --> FE
    SIG --> NS --> TG
```

[architecture-diagrams.md](architecture-diagrams.md) has the context, container, sequence, topic, data model and deployment diagrams. The system generates signals only; it has no order-execution code.

## Repositories

| Repository | Stack | Role |
|---|---|---|
| [trading-data-processing-core](https://github.com/stitch80-trading-system/trading-data-processing-core) | Kotlin, Kafka Streams, JVM 21 | Signal engine: indicators, EMA Wave signals, stop-loss levels |
| [binance-kafka-producer](https://github.com/stitch80-trading-system/binance-kafka-producer) | Kotlin, OkHttp, JVM 17 | Real-time Binance market data into Kafka |
| [hyperliquid-kafka-producer](https://github.com/stitch80-trading-system/hyperliquid-kafka-producer) | Kotlin, OkHttp, JVM 17 | Real-time Hyperliquid market data into Kafka |
| [binance-historical-data-loader](https://github.com/stitch80-trading-system/binance-historical-data-loader) | Kotlin, Spring Boot WebFlux, JVM 17 | Backfills Binance klines from the REST API |
| [hyperliquid-historical-data-loader](https://github.com/stitch80-trading-system/hyperliquid-historical-data-loader) | Kotlin, Spring Boot WebFlux, JVM 17 | Backfills Hyperliquid klines from the REST API |
| [data-downloader](https://github.com/stitch80-trading-system/data-downloader) | Python, yfinance, confluent-kafka | Yahoo Finance daily bars to CSV and then Kafka |
| [backtest-analyzer](https://github.com/stitch80-trading-system/backtest-analyzer) | Python | Trade simulator, parameter sweep, selection and portfolio analysis |
| [trading-frontend](https://github.com/stitch80-trading-system/trading-frontend) | TypeScript, Next.js, Lightweight Charts | Read-only chart and backtest viewer over TimescaleDB |
| [notification-service](https://github.com/stitch80-trading-system/notification-service) | Kotlin, Ktor, JVM 21 | Telegram signal delivery and subscriber management |
| [devops](https://github.com/stitch80-trading-system/devops) | Docker Compose, SQL, Python | Local and production stacks, database schema, monitoring, registry scripts |
| [docs](https://github.com/stitch80-trading-system/docs) | Markdown, Python | This repository: architecture, decisions, plans and reports |

## What to read first

- [Case study: how a pre-registered experiment stopped the strategy](case-study-ema-wave-stop.md)
- [The go / no-go review](reports/2026-12-22-ema-wave-go-no-go-review.md)
- Architecture decision records: [engine as source of truth](adr/0001-signal-engine-is-source-of-truth.md), [instrument registry as control plane](adr/0002-instrument-registry-is-the-control-plane.md)
- [CONTEXT.md](CONTEXT.md), the glossary
- [ema-wave-strategy.md](ema-wave-strategy.md), the strategy reference
- [Engineering log](plans/README.md), the phase-by-phase plans and handoffs
- [EXECUTION_MODEL.md](https://github.com/stitch80-trading-system/backtest-analyzer/blob/develop/ema_wave/EXECUTION_MODEL.md) in `backtest-analyzer`, the execution rules the simulators are specified against (the review found the sweep path does not apply all of its data guards)

## Repository layout

| Path | Contents |
|---|---|
| `adr/` | Architecture decision records |
| `plans/` | Engineering log: plans, designs and outcome handoffs |
| `reports/` | [Index of reports](reports/README.md): coverage, regression and backtest reports, the go / no-go review, and their data |
| `data/` | Instrument universe CSV files |
| `strategies/` | The Divergence+Momentum strategy, removed from the engine on 2026-09-05, kept as a document and source snapshot |
| `charts/`, `chart-generator/` | Strategy example charts (including the removed strategy) and the Python scripts that draw them |
| `*.md` at the root | Architecture diagrams, glossary, strategy references, backtest findings, case study |

## License

[MIT](LICENSE)
