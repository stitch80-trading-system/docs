# Trading System Architecture Diagrams

The system generates signals only; it contains no order-execution code. EMA Wave is the only strategy in the signal engine.

## Table of Contents

1. [C4 System Context (Level 1)](#1-c4-system-context-level-1)
2. [C4 Container Diagram (Level 2)](#2-c4-container-diagram-level-2)
3. [Data Pipeline Workflow](#3-data-pipeline-workflow)
4. [Sequence: Signal Detection & Notification Delivery](#4-sequence-signal-detection--notification-delivery)
5. [Sequence: User Registration & Approval](#5-sequence-user-registration--approval)
6. [Kafka Topic Topology](#6-kafka-topic-topology)
7. [Database Entity-Relationship Diagram](#7-database-entity-relationship-diagram)
8. [User Status State Machine](#8-user-status-state-machine)
9. [Deployment Diagram](#9-deployment-diagram)
10. [Multi-Exchange Data Flow](#10-multi-exchange-data-flow-binance--hyperliquid--yahoo)

---

## 1. C4 System Context (Level 1)

Shows the Trading System as a whole and its interactions with external actors and systems.

```mermaid
C4Context
    title System Context Diagram — Trading System

    Person(trader, "Trader", "Receives signal notifications via Telegram")
    Person(admin, "Admin", "Approves users, monitors dashboards")

    Enterprise_Boundary(b0, "Trading System Boundary") {
        System(tradingSystem, "Trading System", "Ingests market data, computes indicators, generates EMA Wave signals, replays them in backtests and delivers notifications")
    }

    System_Ext(binance, "Binance", "Cryptocurrency exchange providing real-time and historical market data")
    System_Ext(hyperliquid, "Hyperliquid", "DEX providing real-time and historical data for crypto and traditional assets (S&P500, Gold, Oil, forex)")
    System_Ext(yahoo, "Yahoo Finance", "Daily bars for traditional assets, used as a proxy data source")
    System_Ext(telegram, "Telegram", "Messaging platform for signal delivery and user management")

    Rel(binance, tradingSystem, "Market data (klines)", "WebSocket / REST API")
    Rel(hyperliquid, tradingSystem, "Market data (klines)", "WebSocket / REST API")
    Rel(yahoo, tradingSystem, "Daily bars", "HTTPS (yfinance)")
    Rel(tradingSystem, telegram, "Signal notifications, user commands", "HTTPS Bot API")
    Rel(trader, telegram, "Receives signals, sends /start /stop /status")
    Rel(admin, telegram, "Sends /approve /reject /revoke /users")
    Rel(admin, tradingSystem, "Views charts, backtest results and dashboards")
```

---

## 2. C4 Container Diagram (Level 2)

Shows all services, data stores, and infrastructure components within the system.

```mermaid
C4Container
    title Container Diagram — Trading System

    Person(trader, "Trader", "Receives signals via Telegram")
    Person(admin, "Admin", "Manages users and monitors system")

    System_Ext(binanceWs, "Binance WebSocket API", "Real-time kline streams")
    System_Ext(binanceRest, "Binance REST API", "Historical kline data")
    System_Ext(hyperliquidWs, "Hyperliquid WebSocket API", "Real-time candle streams (crypto and traditional assets)")
    System_Ext(hyperliquidRest, "Hyperliquid REST API", "Historical candle data")
    System_Ext(yahooApi, "Yahoo Finance", "Daily bars")
    System_Ext(telegramApi, "Telegram Bot API", "Message delivery")

    System_Boundary(ingestion, "Data Ingestion") {
        Container(producer, "binance-kafka-producer", "Kotlin, OkHttp, JVM 17", "Publishes real-time closed klines from the Binance WebSocket, after a REST warmup")
        Container(loader, "binance-historical-data-loader", "Kotlin, Spring Boot WebFlux, JVM 17", "Backfills Binance futures klines on demand")
        Container(hlProducer, "hyperliquid-kafka-producer", "Kotlin, OkHttp, JVM 17", "Publishes real-time candle updates from the Hyperliquid WebSocket, after a REST warmup")
        Container(hlLoader, "hyperliquid-historical-data-loader", "Kotlin, Spring Boot WebFlux, JVM 17", "Backfills Hyperliquid candles on demand")
        Container(downloader, "data-downloader", "Python, yfinance", "Downloads Yahoo daily bars to CSV and loads them into Kafka")
    }

    System_Boundary(processing, "Stream Processing") {
        Container(processor, "trading-data-processing-core", "Kotlin, Kafka Streams, JVM 21", "Computes ATR, ADX and EMA ribbon values, generates EMA Wave signals and stop-loss levels")
    }

    System_Boundary(delivery, "Notification Delivery") {
        Container(notifier, "notification-service", "Kotlin, Ktor, JVM 21", "Consumes signal events, sends Telegram notifications to approved users")
    }

    System_Boundary(research, "Research and Registry") {
        Container(scripts, "devops scripts", "Python", "Registry seeding and publishing, replay sweep, selection")
        Container(analyzer, "backtest-analyzer", "Python", "Replays engine signals into trades and portfolio results")
        Container(frontend, "trading-frontend", "Next.js", "Read-only charts and backtest pages")
    }

    System_Boundary(dataStores, "Data Stores") {
        ContainerDb(kafka, "Apache Kafka", "KRaft, 3 brokers in development", "raw, hist, proxy, enriched, signals and config topics")
        ContainerDb(schemaRegistry, "Schema Registry", "Confluent 7.6", "Avro schema versioning and validation")
        ContainerDb(timescaleDb, "TimescaleDB", "PostgreSQL 16", "Enriched klines, instrument registry, backtest results, notification users and log")
        Container(kafkaConnect, "Kafka Connect", "JDBC Sink Connector", "Upserts enriched klines into TimescaleDB")
    }

    System_Boundary(monitoring, "Monitoring and Observability") {
        Container(prometheus, "Prometheus", "Metrics store", "Scrapes metrics from services and exporters")
        Container(grafana, "Grafana", "Dashboards", "Service, pipeline, host and container metrics")
        Container(alertmanager, "Alertmanager", "Alert routing", "Sends alerts to an operator Telegram chat")
        Container(conduktor, "Conduktor", "Kafka UI", "Topic browsing, development stack only")
    }

    Rel(binanceWs, producer, "Streams klines", "wss")
    Rel(binanceRest, loader, "GET /fapi/v1/klines", "HTTPS")
    Rel(hyperliquidWs, hlProducer, "Streams candles", "wss")
    Rel(hyperliquidRest, hlLoader, "POST /info candleSnapshot", "HTTPS")
    Rel(yahooApi, downloader, "Daily bars", "HTTPS")
    Rel(producer, kafka, "Publishes raw.binance.klines.*")
    Rel(loader, kafka, "Publishes hist.binance.klines.*")
    Rel(hlProducer, kafka, "Publishes raw.hyperliquid.klines.*")
    Rel(hlLoader, kafka, "Publishes hist.hyperliquid.klines.*")
    Rel(downloader, kafka, "Publishes proxy.yahoo.klines.*")
    Rel(scripts, timescaleDb, "Reads and writes registry and results")
    Rel(scripts, kafka, "Publishes config.instruments")
    Rel(kafka, processor, "Consumes kline topics by pattern, and config.instruments when the registry is enabled")
    Rel(processor, kafka, "Publishes enriched.klines, enriched.klines.backtest and signals")
    Rel(processor, schemaRegistry, "Registers and fetches Avro schemas")
    Rel(kafka, kafkaConnect, "Consumes enriched topics")
    Rel(kafkaConnect, timescaleDb, "UPSERT")
    Rel(timescaleDb, analyzer, "Exported signals and candles")
    Rel(timescaleDb, frontend, "SQL, read-only")
    Rel(kafka, notifier, "Consumes signals")
    Rel(notifier, timescaleDb, "Users and notification log", "JDBC")
    Rel(notifier, telegramApi, "Sends signal messages, receives commands", "HTTPS")
    Rel(trader, telegramApi, "Sends commands, receives notifications")
    Rel(admin, telegramApi, "Approves and rejects users")
    Rel(admin, frontend, "Views charts and backtests")
    Rel(admin, grafana, "Views dashboards")
    Rel(prometheus, grafana, "PromQL queries")
    Rel(prometheus, alertmanager, "Firing alerts")

    UpdateLayoutConfig($c4ShapeInRow="3", $c4BoundaryInRow="2")
```

The loaders and data-downloader also register their Avro schemas with the Schema Registry, as do the producers.

---

## 3. Data Pipeline Workflow

Shows the end-to-end data processing flow from market data ingestion to notification delivery.

```mermaid
flowchart TB
    subgraph External["External Systems"]
        BinanceWS["Binance WebSocket API"]
        BinanceREST["Binance futures REST API<br/><i>GET /fapi/v1/klines</i>"]
        HyperliquidWS["Hyperliquid WebSocket API"]
        HyperliquidREST["Hyperliquid REST API<br/><i>POST /info (candleSnapshot)</i>"]
        Yahoo["Yahoo Finance"]
    end

    subgraph Ingestion["Data Ingestion Layer"]
        Producer["<b>binance-kafka-producer</b><br/>Closed candles only<br/>REST warmup on start"]
        Loader["<b>binance-historical-data-loader</b><br/>On-demand backfill jobs"]
        HLProducer["<b>hyperliquid-kafka-producer</b><br/>Live candle updates<br/>REST warmup on start"]
        HLLoader["<b>hyperliquid-historical-data-loader</b><br/>On-demand backfill jobs"]
        Downloader["<b>data-downloader</b><br/>CSV download and Kafka load"]
    end

    subgraph Kafka["Apache Kafka (KRaft)"]
        RawBinanceKlines[["raw.binance.klines.&lt;symbol&gt;.&lt;interval&gt;<br/><i>3 partitions, 7-day retention</i>"]]
        HistBinanceKlines[["hist.binance.klines.&lt;symbol&gt;.&lt;interval&gt;<br/><i>1 partition, unlimited retention</i>"]]
        RawHLKlines[["raw.hyperliquid.klines.&lt;coin&gt;.&lt;interval&gt;<br/><i>3 partitions, 7-day retention</i>"]]
        HistHLKlines[["hist.hyperliquid.klines.&lt;coin&gt;.&lt;interval&gt;<br/><i>1 partition, unlimited retention</i>"]]
        ProxyKlines[["proxy.yahoo.klines.&lt;coin&gt;.&lt;interval&gt;<br/><i>1 partition, unlimited retention</i>"]]
        ConfigTopic[["config.instruments<br/><i>compacted</i>"]]
        EnrichedTopic[["enriched.klines<br/><i>3 partitions, 30-day retention</i>"]]
        EnrichedBacktest[["enriched.klines.backtest<br/><i>3 partitions, 30-day retention</i>"]]
        SignalsTopic[["signals<br/><i>3 partitions, 7-day retention</i>"]]
    end

    subgraph Processing["Stream Processing Layer"]
        subgraph Engine["trading-data-processing-core (Kafka Streams, exactly-once)"]
            Indicators["ATR, ADX (optional filter)<br/>EMA(34) ribbon, EMA(8), EMA(21)<br/>swing pivots"]
            Detector["EMA Wave signal detector<br/>(BUY / SELL)"]
            Stops["Stop-loss levels<br/>(ATR offset, recent swing, ribbon offset)"]
            Trail["Trailing stop<br/>(off by default)"]
        end
    end

    subgraph Storage["Data Storage Layer"]
        Registry[("Instrument registry tables")]
        Publisher["registry_publish.py"]
        Connect["Kafka Connect<br/>JDBC Sink"]
        TimescaleDB[("TimescaleDB<br/>enriched_klines<br/>enriched_klines_backtest")]
    end

    subgraph Consumption["Consumers of stored data"]
        Frontend["trading-frontend"]
        Analyzer["backtest-analyzer"]
    end

    subgraph Notification["Notification Layer"]
        Notifier["<b>notification-service</b><br/>Kafka consumer and Telegram bot"]
        NotifDB[("notification_users<br/>notification_log")]
        Telegram["Telegram Bot API"]
        Trader(["Trader"])
    end

    BinanceWS --> Producer
    BinanceREST --> Loader
    HyperliquidWS --> HLProducer
    HyperliquidREST --> HLLoader
    Yahoo --> Downloader

    Producer --> RawBinanceKlines
    Loader --> HistBinanceKlines
    HLProducer --> RawHLKlines
    HLLoader --> HistHLKlines
    Downloader --> ProxyKlines

    Registry --> Publisher --> ConfigTopic

    RawBinanceKlines -->|"real-time branch"| Engine
    RawHLKlines -->|"real-time branch"| Engine
    HistBinanceKlines -->|"backtest branch"| Engine
    HistHLKlines -->|"backtest branch"| Engine
    ProxyKlines -->|"backtest branch"| Engine
    ConfigTopic -.->|"global store, off by default"| Engine

    Indicators --> Detector --> Stops --> Trail

    Engine -->|"real-time candles"| EnrichedTopic
    Engine -->|"backtest candles"| EnrichedBacktest
    Engine -->|"real-time signals, forwarding off by default"| SignalsTopic

    EnrichedTopic --> Connect
    EnrichedBacktest --> Connect
    Connect -->|"UPSERT"| TimescaleDB

    TimescaleDB --> Frontend
    TimescaleDB -->|"exports"| Analyzer

    SignalsTopic --> Notifier
    Notifier <-->|"users and dedup log"| NotifDB
    Notifier -->|"send signal message"| Telegram
    Telegram -->|"notification"| Trader
```

---

## 4. Sequence: Signal Detection & Notification Delivery

Shows the lifecycle of a single candle through signal detection to Telegram delivery. Binance is the example source. Hyperliquid candles differ in one respect: the producer publishes updates that are not marked closed, and the engine treats a candle as closed when an update with a new open time arrives. Forwarding to the `signals` topic is switched off by default (`ema-wave.forward-signals = false`).

```mermaid
sequenceDiagram
    autonumber
    participant B as Binance WebSocket
    participant P as binance-kafka-producer
    participant K as Kafka
    participant S as trading-data-processing-core
    participant SS as State Store<br/>(RocksDB)
    participant KC as Kafka Connect
    participant DB as TimescaleDB
    participant N as notification-service
    participant T as Telegram API
    participant U as Trader

    B->>P: WebSocket kline update (JSON)
    P->>P: Parse JSON, check isClosed=true
    P->>K: Publish KlineEvent (Avro)<br/>to raw.binance.klines.btcusdt.4h

    K->>S: Deliver record (pattern match)
    S->>SS: Load IndicatorState for BTCUSDT:4h
    SS-->>S: State

    Note over S: Compute indicators
    S->>S: ATR, EMA(34) ribbon, EMA(8), EMA(21), ADX if enabled
    S->>S: Update confirmed swing pivots

    Note over S: EMA Wave detection
    S->>S: Trend, crossover, pullback, entry trigger, regime filter, cooldown
    S->>S: Compute stop-loss levels, update position state

    S->>SS: Persist updated IndicatorState
    S->>K: Publish EnrichedKlineEvent<br/>to enriched.klines
    opt forward-signals enabled and candle recent
        S->>K: Publish SignalEvent<br/>to signals
    end

    par Enriched data storage
        K->>KC: Deliver enriched.klines record
        KC->>DB: UPSERT into enriched_klines
    and Signal notification
        K->>N: Deliver signals record
        N->>DB: Select approved users
        DB-->>N: User list
        loop For each approved user
            N->>DB: Check notification_log (eventId, userId)
            DB-->>N: Not sent yet
            N->>T: sendMessage(chatId, formatted signal)
            T->>U: Signal direction, symbol, interval and stop-loss
            N->>DB: Insert notification_log (SENT)
        end
        N->>K: Commit consumer offset
    end
```

---

## 5. Sequence: User Registration & Approval

Shows the Telegram bot user lifecycle from registration through admin approval.

```mermaid
sequenceDiagram
    autonumber
    participant U as New User
    participant T as Telegram API
    participant B as notification-service<br/>(TelegramBot)
    participant DB as Notification DB
    participant A as Admin

    Note over U,A: User Registration
    U->>T: /start
    T->>B: Command: /start (telegramId, username)
    B->>DB: findByTelegramId(id)
    DB-->>B: null (new user)
    B->>DB: createUser(id, username, firstName) → PENDING
    B->>T: "Your access request has been submitted"
    T->>U: Confirmation message

    Note over U,A: Admin Notification
    loop For each admin in config.adminIds
        B->>T: Access request notification<br/>with [Approve] [Reject] inline buttons
        T->>A: Notification with inline keyboard
    end

    Note over U,A: Admin Approval (via inline button)
    A->>T: Clicks [Approve] button
    T->>B: CallbackQuery: approve:12345
    B->>DB: updateStatus(12345, APPROVED, adminId)
    B->>T: Edit admin message → "Approved user 12345"
    T->>A: Updated message
    B->>T: "Your access has been approved!"
    T->>U: Approval notification

    Note over U,A: User now receives signal notifications
```

---

## 6. Kafka Topic Topology

Shows the main Kafka topics, their producers, and consumers. Kafka Streams changelog topics and Kafka Connect internal topics are not shown. The Binance producer can also publish `raw.binance.trades.<symbol>`; this is disabled by default and nothing consumes it.

```mermaid
flowchart LR
    subgraph Producers
        P["binance-kafka-producer<br/><i>:8085</i>"]
        L["binance-historical-<br/>data-loader<br/><i>:8090</i>"]
        HLP["hyperliquid-kafka-<br/>producer<br/><i>:8087</i>"]
        HLL["hyperliquid-historical-<br/>data-loader<br/><i>:8092</i>"]
        DD["data-downloader"]
        RP["registry_publish.py"]
        S["trading-data-<br/>processing-core<br/><i>:9190</i>"]
    end

    subgraph Topics["Kafka Topics"]
        direction TB
        RK["raw.binance.klines.&lt;symbol&gt;.&lt;interval&gt;<br/><i>3 part | 7d</i>"]
        HK["hist.binance.klines.&lt;symbol&gt;.&lt;interval&gt;<br/><i>1 part | unlimited</i>"]
        RHL["raw.hyperliquid.klines.&lt;coin&gt;.&lt;interval&gt;<br/><i>3 part | 7d</i>"]
        HHL["hist.hyperliquid.klines.&lt;coin&gt;.&lt;interval&gt;<br/><i>1 part | unlimited</i>"]
        PY["proxy.yahoo.klines.&lt;coin&gt;.&lt;interval&gt;<br/><i>1 part | unlimited</i>"]
        CI["config.instruments<br/><i>compacted</i>"]
        EK["enriched.klines<br/><i>3 part | 30d</i>"]
        EB["enriched.klines.backtest<br/><i>3 part | 30d</i>"]
        SG["signals<br/><i>3 part | 7d</i>"]
    end

    subgraph Consumers
        SC["trading-data-<br/>processing-core<br/><i>Kafka Streams</i>"]
        KC["Kafka Connect<br/>JDBC Sink"]
        NS["notification-service<br/><i>:8091 / :8188</i>"]
    end

    P -->|"closed candles"| RK
    L -->|"historical candles"| HK
    HLP -->|"candle updates"| RHL
    HLL -->|"historical candles"| HHL
    DD -->|"daily bars"| PY
    RP -->|"registry records"| CI
    S -->|"enriched candles"| EK
    S -->|"enriched backtest candles"| EB
    S -->|"signal events"| SG

    RK --> SC
    RHL --> SC
    HK --> SC
    HHL --> SC
    PY --> SC
    CI -.->|"off by default"| SC
    EK --> KC
    EB --> KC
    SG --> NS

    subgraph SR["Schema Registry :8081"]
        direction TB
        AvroSchemas["Avro schemas<br/>for every topic value"]
    end

    Producers -.->|"register"| SR
    Consumers -.->|"fetch"| SR
```

---

## 7. Database Entity-Relationship Diagram

All tables below live in one TimescaleDB database. The schema is in `devops/docker/init-scripts/`.

### Enriched market data

`enriched_klines_backtest` has the same columns as `enriched_klines`.

```mermaid
erDiagram
    enriched_klines {
        text symbol PK "e.g. BTCUSDT"
        timestamptz open_time PK "candle open time"
        text interval PK "e.g. 4h, 1d"
        timestamptz close_time
        numeric open
        numeric high
        numeric low
        numeric close
        numeric base_volume
        numeric quote_volume
        bigint number_of_trades
        text data_source "venue or proxy"
        timestamptz processing_time
        float8 atr
        float8 adx "only when the ADX filter is on"
        float8 ema_34_high
        float8 ema_34_close
        float8 ema_34_low
        float8 ema_8
        float8 ema_21
        text ew_signal "BUY, SELL, EXIT_LONG, EXIT_SHORT or null"
        text ew_signal_type "EMA21_CONFLUENCE, RIBBON_MIDPOINT, etc."
        text ew_sl_strategy "ATR_OFFSET, RECENT_SWING, RIBBON_OFFSET"
        float8 ew_sl_pct
        float8 ew_sl_price
        float8 ew_sl_atr_price
        float8 ew_sl_atr_pct
        float8 ew_sl_swing_price
        float8 ew_sl_swing_pct
        float8 ew_sl_ribbon_price
        float8 ew_sl_ribbon_pct
        float8 ew_tp1_price "not set by the engine"
        float8 ew_tp2_price "not set by the engine"
        float8 ew_tp3_price "not set by the engine"
    }
```

### Instrument registry and backtest results

See [ADR 0002](adr/0002-instrument-registry-is-the-control-plane.md) for the registry. Only key columns are shown.

```mermaid
erDiagram
    instrument {
        serial id PK
        text underlying UK
        text family
        text cluster_id
    }
    listing {
        serial id PK
        int instrument_id FK
        text venue "binance, hyperliquid or yahoo"
        text storage_symbol UK
        text api_symbol
        boolean costs_modelled
    }
    screener_run {
        text id PK
        timestamptz run_at
        jsonb filters
    }
    universe_version {
        serial id PK
        text screener_run_id FK
        text status "draft, active or retired"
    }
    universe_member {
        int version_id PK
        int listing_id PK
        text interval PK
        text tier "A, B or C"
        int bar_count
        jsonb strategy_overrides
        boolean overrides_verified
        boolean enabled
    }
    backtest_run {
        serial id PK
        text run_uid UK
        int universe_version_id FK
        date split_date
    }
    backtest_result {
        bigserial id PK
        int run_id FK
        text symbol
        text interval
        text variant
        text eval_window "train, test or full"
        jsonb metrics
    }
    instrument_best_config {
        bigserial id PK
        int run_id FK
        text granularity_level "L0 to L5"
        text scope_key
        boolean overrides_verified
    }

    instrument ||--o{ listing : "listed as"
    screener_run ||--o{ universe_version : "produces"
    universe_version ||--o{ universe_member : "contains"
    listing ||--o{ universe_member : "member as"
    universe_version ||--o{ backtest_run : "used by"
    backtest_run ||--o{ backtest_result : "has"
    backtest_run ||--o{ instrument_best_config : "selects"
```

### Notification tables (user management and delivery tracking)

```mermaid
erDiagram
    notification_users {
        bigserial id PK
        bigint telegram_id UK "Telegram user ID"
        text username "Telegram @username"
        text first_name "Telegram first name"
        text status "PENDING/APPROVED/REJECTED/UNSUBSCRIBED/REVOKED"
        timestamptz created_at
        timestamptz status_changed_at
        bigint status_changed_by "admin telegram_id"
    }

    notification_log {
        bigserial id PK
        text event_id "signal eventId from Kafka"
        bigint user_id FK "references notification_users.id"
        text symbol "e.g. BTCUSDT"
        text signal "BUY/SELL"
        text status "SENT/FAILED"
        timestamptz sent_at
    }

    notification_users ||--o{ notification_log : "receives notifications"
```

---

## 8. User Status State Machine

Shows the main status transitions for notification service users. The `/approve`, `/reject` and `/revoke` commands do not check the current status, so an admin can apply them from any state.

```mermaid
stateDiagram-v2
    [*] --> PENDING : /start (new user)

    PENDING --> APPROVED : Admin /approve
    PENDING --> REJECTED : Admin /reject
    PENDING --> PENDING : User /start (no-op)

    APPROVED --> UNSUBSCRIBED : User /stop
    APPROVED --> REVOKED : Admin /revoke
    APPROVED --> APPROVED : User /start (no-op)

    UNSUBSCRIBED --> APPROVED : User /start (auto, no re-approval)
    UNSUBSCRIBED --> REVOKED : Admin /revoke

    REJECTED --> PENDING : User /start (re-apply, needs approval)
    REVOKED --> PENDING : User /start (re-apply, needs approval)

    note right of APPROVED
        Only APPROVED users
        receive signal notifications
    end note

    note right of UNSUBSCRIBED
        Self-service opt-out.
        Re-activation via /start
        does NOT require admin approval.
    end note

    note left of REJECTED
        Re-applying via /start
        creates new PENDING request
        and notifies admins again.
    end note
```

---

## 9. Deployment Diagram

Shows the development stack. The JVM services run as host processes; the infrastructure runs in Docker Compose (`devops/docker/full-stack.yaml`).

```mermaid
flowchart TB
    subgraph HostProcesses["Host processes"]
        BP["binance-kafka-producer<br/>metrics :8085"]
        BH["binance-historical-data-loader<br/>API :8090"]
        HLP["hyperliquid-kafka-producer<br/>metrics :8087"]
        HLH["hyperliquid-historical-data-loader<br/>API :8092"]
        TP["trading-data-processing-core<br/>health :8180 | metrics :9190"]
        NS["notification-service<br/>health :8188 | metrics :8091"]
    end

    subgraph Compose["Docker Compose"]
        subgraph KafkaCluster["Kafka KRaft Cluster"]
            K1["kafka-1<br/>:9092"]
            K2["kafka-2<br/>:9094"]
            K3["kafka-3<br/>:9096"]
            K1 <--> K2
            K2 <--> K3
            K1 <--> K3
        end

        SR["Schema Registry<br/>:8081"]
        KC["Kafka Connect<br/>:8083"]
        TSDB[("TimescaleDB<br/>:5432")]
        FE["trading-frontend<br/>:3001<br/>profile: frontend"]

        subgraph Monitoring["Monitoring"]
            PROM["Prometheus<br/>:9090"]
            GRAF["Grafana<br/>:3000"]
            AM["Alertmanager<br/>:9093"]
            EXP["node-exporter, cAdvisor,<br/>kafka-exporter, postgres-exporter"]
            COND["Conduktor<br/>:8088"]
        end
    end

    subgraph External["External Systems"]
        BINANCE["Binance APIs"]
        HYPERLIQUID["Hyperliquid APIs"]
        TELEGRAM["Telegram Bot API"]
    end

    BINANCE --> BP
    BINANCE --> BH
    HYPERLIQUID --> HLP
    HYPERLIQUID --> HLH

    BP --> K1
    BH --> K1
    HLP --> K1
    HLH --> K1
    K1 --> TP
    TP --> K1
    K1 --> KC
    KC --> TSDB
    TSDB --> FE
    K1 --> NS
    NS --> TSDB
    NS --> TELEGRAM
    SR --- K1

    BP -.->|"metrics"| PROM
    TP -.->|"metrics"| PROM
    NS -.->|"metrics"| PROM
    HLP -.->|"metrics"| PROM
    BH -.->|"metrics"| PROM
    HLH -.->|"metrics"| PROM
    EXP -.-> PROM
    PROM -.-> GRAF
    PROM -.-> AM
    AM -.-> TELEGRAM
    K1 -.-> COND
```

The production stack (`devops/docker/prod.yaml`, described in `devops/PRODUCTION.md`) uses a single Kafka broker, has no Conduktor or frontend and no backtest sink, binds ports to loopback, and runs the JVM services under systemd.

---

## Port Reference

| Service                          | Port | Purpose              |
|----------------------------------|------|----------------------|
| binance-kafka-producer           | 8085 | Prometheus metrics   |
| hyperliquid-kafka-producer       | 8087 | Prometheus metrics   |
| binance-historical-data-loader   | 8090 | REST API + Actuator  |
| hyperliquid-historical-data-loader | 8092 | REST API + Actuator |
| notification-service             | 8091 | Prometheus metrics   |
| notification-service             | 8188 | Health endpoint      |
| trading-data-processing-core     | 8180 | Health endpoint      |
| trading-data-processing-core     | 9190 | Prometheus metrics   |
| Kafka broker 1                   | 9092 | External listener    |
| Kafka broker 2                   | 9094 | External listener    |
| Kafka broker 3                   | 9096 | External listener    |
| Schema Registry                  | 8081 | Avro schema API      |
| Kafka Connect                    | 8083 | Connector REST API   |
| TimescaleDB                      | 5432 | PostgreSQL protocol  |
| Conduktor Platform               | 8088 | Kafka UI             |
| Prometheus                       | 9090 | Metrics store        |
| Grafana                          | 3000 | Dashboards           |
| trading-frontend                 | 3001 | Chart viewer (Compose profile `frontend`; 3000 with `npm run dev`) |
| Alertmanager                     | 9093 | Alert routing to Telegram (host-published) |
| node-exporter                    | 9100 | Host metrics (in-network only) |
| cAdvisor                         | 8080 | Container metrics (in-network only) |
| kafka-exporter                   | 9308 | Kafka broker/consumer-group metrics (in-network only) |
| postgres-exporter                | 9187 | TimescaleDB metrics (in-network only) |

---

## 10. Multi-Exchange Data Flow (Binance + Hyperliquid + Yahoo)

Shows how data from several sources flows through the one processing pipeline.

```mermaid
flowchart TB
    subgraph Sources["Data Sources"]
        BinanceAPI["Binance API<br/>(crypto)"]
        HyperliquidAPI["Hyperliquid API<br/>(crypto and traditional: S&P500, Gold, Oil, stocks, forex)"]
        YahooFinance["Yahoo Finance<br/>(historical daily bars)"]
    end

    subgraph Ingestion["Data Ingestion Layer"]
        BinanceProducer["binance-kafka-producer<br/>:8085"]
        BinanceLoader["binance-historical-data-loader<br/>:8090"]
        HLProducer["hyperliquid-kafka-producer<br/>:8087"]
        HLLoader["hyperliquid-historical-data-loader<br/>:8092"]
        DataDownloader["data-downloader"]
    end

    subgraph Kafka["Kafka Topics"]
        RawBinance["raw.binance.klines.*"]
        HistBinance["hist.binance.klines.*"]
        RawHL["raw.hyperliquid.klines.*"]
        HistHL["hist.hyperliquid.klines.*"]
        ProxyYahoo["proxy.yahoo.klines.*"]
        Enriched["enriched.klines"]
        EnrichedBt["enriched.klines.backtest"]
    end

    subgraph Processing["Processing Core"]
        Processor["trading-data-processing-core<br/>EMA Wave"]
    end

    subgraph Storage["Storage"]
        TimescaleDB[("TimescaleDB")]
    end

    BinanceAPI --> BinanceProducer --> RawBinance
    BinanceAPI --> BinanceLoader --> HistBinance
    HyperliquidAPI --> HLProducer --> RawHL
    HyperliquidAPI --> HLLoader --> HistHL
    YahooFinance --> DataDownloader --> ProxyYahoo

    RawBinance --> Processor
    RawHL --> Processor
    HistBinance --> Processor
    HistHL --> Processor
    ProxyYahoo --> Processor

    Processor --> Enriched
    Processor --> EnrichedBt
    Enriched --> TimescaleDB
    EnrichedBt --> TimescaleDB
```

### Topic Patterns

| Pattern | Source | Content |
|---------|--------|---------|
| `raw.binance.klines.*` | binance-kafka-producer | Real-time closed candles |
| `raw.hyperliquid.klines.*` | hyperliquid-kafka-producer | Real-time candle updates |
| `hist.binance.klines.*` | binance-historical-data-loader | Historical backfill from the futures REST API |
| `hist.hyperliquid.klines.*` | hyperliquid-historical-data-loader | Historical backfill |
| `proxy.yahoo.klines.*` | data-downloader | Yahoo daily bars, marked `dataSource = "proxy"` |

The processing core subscribes by pattern (configured in `application.conf`):
- Real-time branch: `raw.binance.klines.*` and `raw.hyperliquid.klines.*`
- Backtest branch: `hist.binance.klines.*`, `hist.hyperliquid.klines.*` and `proxy.yahoo.klines.*`

### Hyperliquid Asset Naming (HIP-3)

Traditional assets on Hyperliquid use deployer-prefixed names. Market counts are as of 2026-09.

| Deployer | Example Assets | API Format |
|----------|---------------|------------|
| **xyz** (59 markets) | SP500, GOLD, SILVER, CL, AAPL, NVDA, EUR, JPY | `xyz:SP500` |
| **cash** (16 markets) | USA500, TSLA, GOLD, WTI | `cash:USA500` |
| **km** (23 markets) | US500, USTECH, SMALL2000, USBOND | `km:US500` |
| Main dex (229 markets) | BTC, ETH, SOL | `BTC` |
