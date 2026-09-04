# Trading System Architecture Diagrams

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

---

## 1. C4 System Context (Level 1)

Shows the Trading System as a whole and its interactions with external actors and systems.

```mermaid
C4Context
    title System Context Diagram — Trading System

    Person(trader, "Trader", "Receives BUY/SELL signal notifications via Telegram")
    Person(admin, "Admin", "Approves users, monitors dashboards")

    Enterprise_Boundary(b0, "Trading System Boundary") {
        System(tradingSystem, "Trading System", "Ingests cryptocurrency market data, computes technical indicators, detects trading signals, and delivers notifications")
    }

    System_Ext(binance, "Binance", "Cryptocurrency exchange providing real-time and historical market data (BTC, ETH, SOL)")
    System_Ext(hyperliquid, "Hyperliquid", "DEX providing real-time and historical data for crypto and traditional assets (S&P500, Gold, Oil, forex)")
    System_Ext(telegram, "Telegram", "Messaging platform for signal delivery and user management")
    System_Ext(grafanaExt, "Grafana", "Monitoring dashboards for market data and system health")

    Rel(binance, tradingSystem, "Market data (klines, trades)", "WebSocket / REST API")
    Rel(hyperliquid, tradingSystem, "Market data (klines)", "WebSocket / REST API")
    Rel(tradingSystem, telegram, "Signal notifications, user commands", "HTTPS Bot API")
    Rel(tradingSystem, grafanaExt, "Metrics and enriched data", "Prometheus / SQL")
    Rel(trader, telegram, "Receives signals, sends /start /stop /status")
    Rel(admin, telegram, "Sends /approve /reject /revoke /users")
    Rel(admin, grafanaExt, "Views candle charts, indicator overlays, signal annotations")

    UpdateRelStyle(binance, tradingSystem, $offsetY="-30")
    UpdateRelStyle(hyperliquid, tradingSystem, $offsetY="-30")
    UpdateRelStyle(tradingSystem, telegram, $offsetX="-70")
```

---

## 2. C4 Container Diagram (Level 2)

Shows all services, data stores, and infrastructure components within the system.

```mermaid
C4Container
    title Container Diagram — Trading System

    Person(trader, "Trader", "Receives signals via Telegram")
    Person(admin, "Admin", "Manages users and monitors system")

    System_Ext(binanceWs, "Binance WebSocket API", "Real-time kline and trade streams")
    System_Ext(binanceRest, "Binance REST API", "Historical kline data")
    System_Ext(hyperliquidWs, "Hyperliquid WebSocket API", "Real-time kline streams (crypto + traditional assets)")
    System_Ext(hyperliquidRest, "Hyperliquid REST API", "Historical kline data (HIP-3 assets)")
    System_Ext(telegramApi, "Telegram Bot API", "Message delivery")

    System_Boundary(ingestion, "Data Ingestion") {
        Container(producer, "binance-kafka-producer", "Kotlin, OkHttp, JVM 17", "Connects to Binance WebSocket, publishes real-time closed klines and trades to Kafka")
        Container(loader, "binance-historical-data-loader", "Kotlin, Spring Boot WebFlux, JVM 17", "Backfills historical klines from Binance REST API on demand")
        Container(hlProducer, "hyperliquid-kafka-producer", "Kotlin, OkHttp, JVM 17", "Connects to Hyperliquid WebSocket, publishes real-time closed klines to Kafka")
        Container(hlLoader, "hyperliquid-historical-data-loader", "Kotlin, Spring Boot WebFlux, JVM 17", "Backfills historical klines from Hyperliquid REST API on demand")
    }

    System_Boundary(processing, "Stream Processing") {
        Container(processor, "trading-data-processing-core", "Kotlin, Kafka Streams, JVM 21", "Computes RSI, EMA, Stochastic, AO, ATR; detects Divergence+Momentum and EMA Wave BUY/SELL signals with HTF veto")
    }

    System_Boundary(delivery, "Notification Delivery") {
        Container(notifier, "notification-service", "Kotlin, Ktor, JVM 21", "Consumes signal events, fans out Telegram notifications to approved users")
    }

    System_Boundary(dataStores, "Data Stores") {
        ContainerDb(kafka, "Apache Kafka", "3-node KRaft cluster", "Message broker: raw, hist, enriched, signals topics with Avro serialization")
        ContainerDb(schemaRegistry, "Schema Registry", "Confluent 7.6", "Avro schema versioning and validation")
        ContainerDb(timescaleDb, "TimescaleDB", "PostgreSQL 16", "Enriched klines hypertable with 7-day compression")
        ContainerDb(notifDb, "PostgreSQL", "notification schema", "User registry (notification_users) and delivery log (notification_log)")
        Container(kafkaConnect, "Kafka Connect", "JDBC Sink Connector", "Upserts enriched klines from Kafka into TimescaleDB")
    }

    System_Boundary(monitoring, "Monitoring & Observability") {
        Container(prometheus, "Prometheus", "Metrics store", "Scrapes /metrics endpoints from all services")
        Container(grafana, "Grafana", "Dashboards", "OHLCV charts, indicator overlays, signal annotations, system health")
        Container(conduktor, "Conduktor", "Kafka UI", "Topic browsing, consumer group management")
    }

    Rel(binanceWs, producer, "Streams klines and trades", "wss://stream.binance.com:9443")
    Rel(binanceRest, loader, "GET /api/v3/klines", "HTTPS")
    Rel(hyperliquidWs, hlProducer, "Streams klines", "wss://api.hyperliquid.xyz/ws")
    Rel(hyperliquidRest, hlLoader, "GET /info (candleSnapshot)", "HTTPS")
    Rel(producer, kafka, "Publishes to raw.binance.klines.* and raw.binance.trades.*")
    Rel(loader, kafka, "Publishes to hist.binance.klines.*")
    Rel(hlProducer, kafka, "Publishes to raw.hyperliquid.klines.*")
    Rel(hlLoader, kafka, "Publishes to hist.hyperliquid.klines.*")
    Rel(producer, schemaRegistry, "Registers/fetches Avro schemas")
    Rel(loader, schemaRegistry, "Registers/fetches Avro schemas")
    Rel(hlProducer, schemaRegistry, "Registers/fetches Avro schemas")
    Rel(hlLoader, schemaRegistry, "Registers/fetches Avro schemas")
    Rel(kafka, processor, "Consumes kline topics via regex pattern")
    Rel(processor, kafka, "Publishes to enriched.klines and signals")
    Rel(processor, schemaRegistry, "Registers/fetches Avro schemas")
    Rel(kafka, kafkaConnect, "Consumes enriched.klines")
    Rel(kafkaConnect, timescaleDb, "UPSERT into enriched_klines table")
    Rel(kafka, notifier, "Consumes signals topic")
    Rel(notifier, notifDb, "Reads users, writes notification log", "JDBC / HikariCP")
    Rel(notifier, telegramApi, "Sends signal messages, receives commands", "HTTPS")
    Rel(trader, telegramApi, "Sends commands, receives notifications")
    Rel(admin, telegramApi, "Approves/rejects users")
    Rel(producer, prometheus, "Exposes /metrics :8085")
    Rel(hlProducer, prometheus, "Exposes /metrics :8087")
    Rel(processor, prometheus, "Exposes /metrics :9190")
    Rel(notifier, prometheus, "Exposes /metrics :8091")
    Rel(prometheus, grafana, "PromQL queries")
    Rel(timescaleDb, grafana, "SQL queries for candle charts")

    UpdateLayoutConfig($c4ShapeInRow="3", $c4BoundaryInRow="2")
```

---

## 3. Data Pipeline Workflow

Shows the end-to-end data processing flow from market data ingestion to notification delivery.

```mermaid
flowchart TB
    subgraph External["External Systems"]
        BinanceWS["Binance WebSocket API<br/><i>wss://stream.binance.com</i>"]
        BinanceREST["Binance REST API<br/><i>GET /api/v3/klines</i>"]
        HyperliquidWS["Hyperliquid WebSocket API<br/><i>wss://api.hyperliquid.xyz/ws</i>"]
        HyperliquidREST["Hyperliquid REST API<br/><i>POST /info (candleSnapshot)</i>"]
    end

    subgraph Ingestion["Data Ingestion Layer"]
        Producer["<b>binance-kafka-producer</b><br/>OkHttp WebSocket client<br/>Closed-candle filtering"]
        Loader["<b>binance-historical-data-loader</b><br/>Spring WebFlux client<br/>On-demand backfill jobs"]
        HLProducer["<b>hyperliquid-kafka-producer</b><br/>OkHttp WebSocket client<br/>Closed-candle filtering"]
        HLLoader["<b>hyperliquid-historical-data-loader</b><br/>Spring WebFlux client<br/>On-demand backfill jobs"]
    end

    subgraph Kafka["Apache Kafka (KRaft Cluster)"]
        RawBinanceKlines[["raw.binance.klines.&lt;symbol&gt;.&lt;interval&gt;<br/><i>3 partitions, 7-day retention</i>"]]
        RawTrades[["raw.binance.trades.&lt;symbol&gt;<br/><i>3 partitions, 7-day retention</i>"]]
        HistBinanceKlines[["hist.binance.klines.&lt;symbol&gt;.&lt;interval&gt;<br/><i>1 partition, unlimited retention</i>"]]
        RawHLKlines[["raw.hyperliquid.klines.&lt;coin&gt;.&lt;interval&gt;<br/><i>3 partitions, 7-day retention</i>"]]
        HistHLKlines[["hist.hyperliquid.klines.&lt;coin&gt;.&lt;interval&gt;<br/><i>1 partition, unlimited retention</i>"]]
        EnrichedTopic[["enriched.klines<br/><i>3 partitions, 30-day retention</i>"]]
        SignalsTopic[["signals<br/><i>3 partitions, 7-day retention</i>"]]
    end

    subgraph Processing["Stream Processing Layer"]
        Processor["<b>trading-data-processing-core</b><br/>Kafka Streams (exactly-once)"]

        subgraph Indicators["Indicator Computation"]
            RSI["RSI (14)"]
            EMA["EMA (20, 50)"]
            Stoch["Stochastic (K14, D3)"]
            AO["Awesome Oscillator"]
            ATR["ATR (14)"]
        end

        subgraph SignalEngine["Signal Detection Engine"]
            subgraph DivMom["Divergence+Momentum Mode"]
                Pivot["Pivot Detection"]
                Divergence["Divergence Detection<br/>(regular + hidden)"]
            end
            subgraph EmaWaveMode["EMA Wave Mode"]
                EmaRibbon["EMA(34) Ribbon<br/>(High/Close/Low)"]
                EmaCross["EMA(8/21) Crossover"]
            end
            Signal["Signal Generator<br/>(BUY / SELL)"]
            HTFVeto["HTF Veto Filter"]
            SLTP["SL / TP Computation"]
        end
    end

    subgraph Storage["Data Storage Layer"]
        Connect["Kafka Connect<br/>JDBC Sink"]
        TimescaleDB[("TimescaleDB<br/><i>enriched_klines</i><br/>hypertable")]
    end

    subgraph Notification["Notification Layer"]
        Notifier["<b>notification-service</b><br/>Kafka consumer + Telegram bot"]
        NotifDB[("PostgreSQL<br/><i>notification_users</i><br/><i>notification_log</i>")]
        Telegram["Telegram Bot API"]
        Trader(["Trader"])
    end

    BinanceWS -->|"kline & trade streams"| Producer
    BinanceREST -->|"historical klines"| Loader
    HyperliquidWS -->|"kline streams"| HLProducer
    HyperliquidREST -->|"historical klines"| HLLoader

    Producer -->|"closed candles"| RawBinanceKlines
    Producer -->|"individual trades"| RawTrades
    Loader -->|"backfill candles"| HistBinanceKlines
    HLProducer -->|"closed candles"| RawHLKlines
    HLLoader -->|"backfill candles"| HistHLKlines

    RawBinanceKlines -->|"regex subscription"| Processor
    HistBinanceKlines -->|"regex subscription"| Processor
    RawHLKlines -->|"regex subscription"| Processor
    HistHLKlines -->|"regex subscription"| Processor

    Processor --> Indicators
    Indicators --> SignalEngine
    Pivot --> Divergence --> Signal
    EmaRibbon --> EmaCross --> Signal
    Signal --> HTFVeto --> SLTP

    Processor -->|"all candles + indicators"| EnrichedTopic
    Processor -->|"BUY/SELL events only"| SignalsTopic

    EnrichedTopic --> Connect
    Connect -->|"UPSERT"| TimescaleDB

    SignalsTopic --> Notifier
    Notifier <-->|"users & dedup log"| NotifDB
    Notifier -->|"send signal message"| Telegram
    Telegram -->|"notification"| Trader
```

---

## 4. Sequence: Signal Detection & Notification Delivery

Shows the full lifecycle of a single candle through signal detection to Telegram delivery. Binance is shown as the example source; the same flow applies to Hyperliquid data via `hyperliquid-kafka-producer` → `raw.hyperliquid.klines.*` topics.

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
    participant NDB as Notification DB
    participant T as Telegram API
    participant U as Trader

    B->>P: WebSocket kline update (JSON)
    P->>P: Parse JSON, check isClosed=true
    P->>K: Publish KlineEvent (Avro)<br/>→ raw.binance.klines.btcusdt.1h

    K->>S: Deliver record (regex match)
    S->>SS: Load IndicatorState for BTCUSDT:1h
    SS-->>S: State (RSI history, EMA values, pivots...)

    Note over S: Compute indicators
    S->>S: RSI(14), EMA(20,50), Stochastic(K14,D3), AO, ATR(14)

    Note over S: Detect pivots & divergences
    S->>S: PivotDetector.detect(snapshot, state)
    S->>S: DivergenceDetector.detect(state)

    Note over S: Signal detection pipeline
    S->>S: Check pending HTF veto (deferred signals)
    S->>S: SignalDetector.detect() → BUY (divergence+momentum)
    S->>SS: Load HTF state for BTCUSDT:4h
    SS-->>S: HTF state (RSI, stochK)
    S->>S: Apply HTF veto filter → PASS
    S->>S: Compute SL (ATR-based) & TP (3 levels)

    S->>SS: Persist updated IndicatorState
    S->>K: Publish EnrichedKlineEvent<br/>→ enriched.klines
    S->>K: Publish SignalEvent (BUY)<br/>→ signals

    par Enriched data storage
        K->>KC: Deliver enriched.klines record
        KC->>DB: UPSERT into enriched_klines table
    and Signal notification
        K->>N: Deliver signals record
        N->>NDB: SELECT users WHERE status = APPROVED
        NDB-->>N: [user1, user2, user3]
        loop For each approved user
            N->>NDB: Check notification_log (eventId, userId)
            NDB-->>N: Not sent yet
            N->>T: sendMessage(chatId, formatted signal)
            T->>U: BUY BTCUSDT 1h<br/>SL: $44,500 | TP1-3: $46K/$47.5K/$49K
            N->>NDB: INSERT notification_log (SENT)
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

Shows all Kafka topics, their producers, and consumers.

```mermaid
flowchart LR
    subgraph Producers
        P["binance-kafka-producer<br/><i>:8085</i>"]
        L["binance-historical-<br/>data-loader<br/><i>:8090</i>"]
        HLP["hyperliquid-kafka-<br/>producer<br/><i>:8087</i>"]
        HLL["hyperliquid-historical-<br/>data-loader<br/><i>:8092</i>"]
        S["trading-data-<br/>processing-core<br/><i>:9190</i>"]
    end

    subgraph Topics["Kafka Topics"]
        direction TB
        RT["raw.binance.trades.&lt;symbol&gt;<br/><i>key: symbol | 3 part | 7d</i>"]
        RK["raw.binance.klines.&lt;symbol&gt;.&lt;interval&gt;<br/><i>key: symbol | 3 part | 7d</i>"]
        HK["hist.binance.klines.&lt;symbol&gt;.&lt;interval&gt;<br/><i>key: symbol | 1 part | unlimited</i>"]
        RHL["raw.hyperliquid.klines.&lt;coin&gt;.&lt;interval&gt;<br/><i>key: coin | 3 part | 7d</i>"]
        HHL["hist.hyperliquid.klines.&lt;coin&gt;.&lt;interval&gt;<br/><i>key: coin | 1 part | unlimited</i>"]
        EK["enriched.klines<br/><i>key: symbol | 3 part | 30d</i>"]
        SG["signals<br/><i>key: symbol | 3 part | 7d</i>"]
    end

    subgraph Consumers
        SC["trading-data-<br/>processing-core<br/><i>Kafka Streams</i>"]
        KC["Kafka Connect<br/>JDBC Sink"]
        NS["notification-service<br/><i>:8091 / :8188</i>"]
    end

    P -->|"trades"| RT
    P -->|"closed candles"| RK
    L -->|"historical candles"| HK
    HLP -->|"closed candles"| RHL
    HLL -->|"historical candles"| HHL
    S -->|"enriched candles"| EK
    S -->|"BUY/SELL events"| SG

    RK -->|"regex: raw.binance.klines.*"| SC
    HK -->|"regex: hist.binance.klines.*"| SC
    RHL -->|"regex: raw.hyperliquid.klines.*"| SC
    HHL -->|"regex: hist.hyperliquid.klines.*"| SC
    EK --> KC
    SG --> NS

    subgraph SR["Schema Registry :8081"]
        direction TB
        AvroSchemas["KlineEvent<br/>HistoricalKlineEvent<br/>TradeEvent<br/>EnrichedKlineEvent<br/>SignalEvent"]
    end

    P -.->|"register/fetch"| SR
    L -.->|"register/fetch"| SR
    HLP -.->|"register/fetch"| SR
    HLL -.->|"register/fetch"| SR
    S -.->|"register/fetch"| SR
```

---

## 7. Database Entity-Relationship Diagram

### TimescaleDB (enriched market data)

```mermaid
erDiagram
    enriched_klines {
        text symbol PK "e.g. BTCUSDT"
        timestamptz open_time PK "candle open time"
        text interval PK "e.g. 1h, 5m"
        float8 open
        float8 high
        float8 low
        float8 close
        float8 volume
        timestamptz close_time
        float8 rsi "RSI(14)"
        float8 ema_short "EMA(20)"
        float8 ema_long "EMA(50)"
        float8 stoch_k "Stochastic %K"
        float8 stoch_d "Stochastic %D"
        float8 ao "Awesome Oscillator"
        float8 atr "ATR(14)"
        text divergence "bullish/bearish/none"
        text signal "BUY/SELL/null (Divergence+Momentum)"
        text signal_type "divergence+momentum/stochastic"
        float8 sl_price "stop-loss price"
        float8 tp1_price "take-profit level 1"
        float8 tp2_price "take-profit level 2"
        float8 tp3_price "take-profit level 3"
        text ew_signal "BUY/SELL/null (EMA Wave)"
        text ew_signal_type "EMA21_CONFLUENCE/RIBBON_MIDPOINT/etc."
        text ew_sl_strategy "ATR_OFFSET/RECENT_SWING/RIBBON_OFFSET"
        float8 ew_sl_pct "stop-loss percentage"
        float8 ew_sl_price "stop-loss price"
        float8 ew_tp1_price "take-profit level 1"
        float8 ew_tp2_price "take-profit level 2"
        float8 ew_tp3_price "take-profit level 3"
    }
```

### Notification Service DB (user management & delivery tracking)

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

Shows all possible status transitions for notification service users.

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

Shows all Docker containers, ports, and network topology.

```mermaid
flowchart TB
    subgraph DockerNetwork["Docker Network"]

        subgraph KafkaCluster["Kafka KRaft Cluster"]
            K1["kafka-1<br/>:9092 (external)<br/>:9090 (internal)"]
            K2["kafka-2<br/>:9094 (external)<br/>:9091 (internal)"]
            K3["kafka-3<br/>:9096 (external)<br/>:9093 (internal)"]
            K1 <--> K2
            K2 <--> K3
            K1 <--> K3
        end

        SR["Schema Registry<br/>Confluent 7.6<br/>:8081"]
        SR --- K1

        subgraph AppServices["Application Services"]
            BP["binance-kafka-producer<br/>Kotlin / JVM 17<br/>metrics :8085"]
            BH["binance-historical-data-loader<br/>Kotlin / Spring Boot<br/>API :8090"]
            HLP["hyperliquid-kafka-producer<br/>Kotlin / JVM 17<br/>metrics :8087"]
            HLH["hyperliquid-historical-data-loader<br/>Kotlin / Spring Boot<br/>API :8092"]
            TP["trading-data-processing-core<br/>Kotlin / Kafka Streams / JVM 21<br/>health :8180 | metrics :9190"]
            NS["notification-service<br/>Kotlin / Ktor / JVM 21<br/>health :8188 | metrics :8091"]
        end

        KC["Kafka Connect<br/>JDBC Sink Connector<br/>:8083"]

        subgraph Databases["Databases"]
            TSDB[("TimescaleDB<br/>PostgreSQL 16<br/>:5432<br/><i>enriched_klines</i>")]
            NDB[("PostgreSQL<br/>:5432<br/><i>notification_users</i><br/><i>notification_log</i>")]
        end

        subgraph Monitoring["Monitoring Stack"]
            PROM["Prometheus<br/>:9090"]
            GRAF["Grafana<br/>:3000"]
            COND["Conduktor Platform<br/>:8088"]
        end
    end

    subgraph External["External Systems"]
        BINANCE["Binance APIs<br/><i>WebSocket :9443</i><br/><i>REST :443</i>"]
        HYPERLIQUID["Hyperliquid APIs<br/><i>WebSocket + REST</i><br/><i>api.hyperliquid.xyz</i>"]
        TELEGRAM["Telegram Bot API<br/><i>HTTPS :443</i>"]
    end

    BINANCE --> BP
    BINANCE --> BH
    HYPERLIQUID --> HLP
    HYPERLIQUID --> HLH
    NS --> TELEGRAM

    BP --> K1
    BH --> K1
    HLP --> K1
    HLH --> K1
    K1 --> TP
    TP --> K1
    K1 --> KC
    KC --> TSDB
    K1 --> NS
    NS --> NDB

    BP -.->|"/metrics"| PROM
    HLP -.->|"/metrics"| PROM
    TP -.->|"/metrics"| PROM
    NS -.->|"/metrics"| PROM
    PROM -.-> GRAF
    TSDB -.->|"SQL"| GRAF
    K1 -.-> COND
```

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
| Alertmanager                     | 9093 | Alert routing to Telegram (host-published) |
| node-exporter                    | 9100 | Host metrics (in-network only) |
| cAdvisor                         | 8080 | Container metrics (in-network only) |
| kafka-exporter                   | 9308 | Kafka broker/consumer-group metrics (in-network only) |
| postgres-exporter                | 9187 | TimescaleDB metrics (in-network only) |

---

## 10. Multi-Exchange Data Flow (Binance + Hyperliquid)

Shows how data from multiple exchanges flows through the unified processing pipeline.

```mermaid
flowchart TB
    subgraph Sources["Data Sources"]
        BinanceAPI["Binance API<br/>(crypto: BTC, ETH, SOL)"]
        HyperliquidAPI["Hyperliquid API<br/>(traditional: S&P500, Gold, Oil, stocks, forex)"]
        YahooFinance["Yahoo Finance<br/>(historical daily backfill)"]
    end

    subgraph Ingestion["Data Ingestion Layer"]
        BinanceProducer["binance-kafka-producer<br/>(WebSocket real-time)<br/>:8085"]
        BinanceLoader["binance-historical-data-loader<br/>:8090"]
        HLProducer["hyperliquid-kafka-producer<br/>(WebSocket real-time)<br/>:8087"]
        HLLoader["hyperliquid-historical-data-loader<br/>:8092"]
        DataDownloader["data-downloader<br/>(Python: yfinance → CSV → Kafka)"]
    end

    subgraph Kafka["Kafka Topics"]
        RawBinance["raw.binance.klines.*"]
        HistBinance["hist.binance.klines.*"]
        RawHL["raw.hyperliquid.klines.*"]
        HistHL["hist.hyperliquid.klines.*"]
        Enriched["enriched.klines / enriched.klines.backtest"]
    end

    subgraph Processing["Processing Core"]
        Processor["trading-data-processing-core<br/>Kafka Streams"]
        DivMom["Divergence+Momentum<br/>Signal Detector"]
        EmaWave["EMA Wave<br/>Signal Detector"]
        TrailSL["Trailing SL<br/>Position Manager"]
    end

    subgraph Storage["Storage"]
        TimescaleDB[("TimescaleDB<br/>enriched_klines_backtest")]
    end

    BinanceAPI --> BinanceProducer --> RawBinance
    BinanceAPI --> BinanceLoader --> HistBinance
    HyperliquidAPI --> HLProducer --> RawHL
    HyperliquidAPI --> HLLoader --> HistHL
    YahooFinance --> DataDownloader --> HistHL

    RawBinance --> Processor
    HistBinance --> Processor
    RawHL --> Processor
    HistHL --> Processor

    Processor --> DivMom
    Processor --> EmaWave
    EmaWave --> TrailSL

    Processor --> Enriched
    Enriched --> TimescaleDB
```

### Topic Patterns

| Pattern | Source | Content |
|---------|--------|---------|
| `raw.binance.klines.*` | binance-kafka-producer | Real-time closed candles from Binance WebSocket |
| `raw.hyperliquid.klines.*` | hyperliquid-kafka-producer | Real-time closed candles from Hyperliquid WebSocket |
| `hist.binance.klines.*` | binance-historical-data-loader | Historical backfill from Binance REST API |
| `hist.hyperliquid.klines.*` | hyperliquid-historical-data-loader + data-downloader | Historical candles for traditional assets |

The processing core subscribes to all four topic patterns via regex (configured in `application.conf`):
- Real-time: `raw.binance.klines.*` and `raw.hyperliquid.klines.*`
- Historical: `hist.binance.klines.*` and `hist.hyperliquid.klines.*`

### Hyperliquid Asset Naming (HIP-3)

Traditional assets on Hyperliquid use deployer-prefixed names:

| Deployer | Example Assets | API Format |
|----------|---------------|------------|
| **xyz** (59 markets) | SP500, GOLD, SILVER, CL, AAPL, NVDA, EUR, JPY | `xyz:SP500` |
| **cash** (16 markets) | USA500, TSLA, GOLD, WTI | `cash:USA500` |
| **km** (23 markets) | US500, USTECH, SMALL2000, USBOND | `km:US500` |
| Main dex (229 markets) | BTC, ETH, SOL | `BTC` |
