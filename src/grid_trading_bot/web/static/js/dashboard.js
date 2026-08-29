/**
 * GRID TRADING BOT - LIVE TRADINGVIEW DASHBOARD JAVASCRIPT
 */

class GridTradingDashboard {
    constructor() {
        this.chart = null;
        this.candleSeries = null;
        this.gridPriceLines = [];
        this.ws = null;
        this.reconnectTimer = null;
        this.currentTab = 'grid';
        this.state = null;

        this.init();
    }

    async init() {
        this.initChart();
        this.initEventListeners();
        await this.loadCandles();
        this.connectWebSocket();
    }

    // =========================================================================
    // TRADINGVIEW LIGHTWEIGHT CHARTS SETUP
    // =========================================================================
    initChart() {
        const container = document.getElementById('chartContainer');
        if (!container || typeof LightweightCharts === 'undefined') {
            console.warn('LightweightCharts library not loaded, using fallback rendering.');
            return;
        }

        this.chart = LightweightCharts.createChart(container, {
            layout: {
                background: { color: 'transparent' },
                textColor: '#8b949e',
                fontFamily: "'JetBrains Mono', monospace",
            },
            grid: {
                vertLines: { color: 'rgba(255, 255, 255, 0.04)' },
                horzLines: { color: 'rgba(255, 255, 255, 0.04)' },
            },
            crosshair: {
                mode: LightweightCharts.CrosshairMode.Normal,
            },
            rightPriceScale: {
                borderColor: 'rgba(255, 255, 255, 0.08)',
            },
            timeScale: {
                borderColor: 'rgba(255, 255, 255, 0.08)',
                timeVisible: true,
                secondsVisible: false,
            },
        });

        this.candleSeries = this.chart.addCandlestickSeries({
            upColor: '#00e676',
            downColor: '#ff5252',
            borderVisible: false,
            wickUpColor: '#00e676',
            wickDownColor: '#ff5252',
        });

        // Responsive resize
        window.addEventListener('resize', () => {
            if (this.chart && container) {
                this.chart.applyOptions({
                    width: container.clientWidth,
                    height: container.clientHeight,
                });
            }
        });
    }

    async loadCandles() {
        try {
            const res = await fetch('/api/candles');
            if (res.ok) {
                const data = await res.json();
                if (this.candleSeries && data && data.length > 0) {
                    this.candleSeries.setData(data);
                    this.lastCandle = Object.assign({}, data[data.length - 1]);
                    this.chart.timeScale().fitContent();
                }
            }
        } catch (e) {
            console.error('Failed to load candles:', e);
        }
    }

    updateGridLines(gridData) {
        if (!this.candleSeries) return;

        // Clear existing grid lines
        this.gridPriceLines.forEach(line => this.candleSeries.removePriceLine(line));
        this.gridPriceLines = [];

        if (!gridData || !gridData.levels) return;

        const centralPrice = gridData.central_price || 0;

        gridData.levels.forEach(lvl => {
            const isBuy = lvl.price < centralPrice;
            const lineColor = isBuy ? '#00e676' : '#ff5252';
            const title = isBuy ? `BUY ${lvl.price}` : `SELL ${lvl.price}`;

            const line = this.candleSeries.createPriceLine({
                price: lvl.price,
                color: lineColor,
                lineWidth: 1,
                lineStyle: LightweightCharts.LineStyle.Dashed,
                axisLabelVisible: true,
                title: title,
            });
            this.gridPriceLines.push(line);
        });

        // Add Central Price Line
        if (centralPrice > 0) {
            const centerLine = this.candleSeries.createPriceLine({
                price: centralPrice,
                color: '#ffd600',
                lineWidth: 2,
                lineStyle: LightweightCharts.LineStyle.Solid,
                axisLabelVisible: true,
                title: `CENTER ${centralPrice}`,
            });
            this.gridPriceLines.push(centerLine);
        }
    }

    // =========================================================================
    // WEBSOCKET REAL-TIME SYNC
    // =========================================================================
    connectWebSocket() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws/live`;

        this.ws = new WebSocket(wsUrl);

        this.ws.onopen = () => {
            console.log('Connected to Bot WebSocket.');
            if (this.reconnectTimer) {
                clearInterval(this.reconnectTimer);
                this.reconnectTimer = null;
            }
            this.addLogEntry({
                timestamp: new Date().toLocaleTimeString(),
                level: 'SUCCESS',
                message: 'Connected to Live Trading WebSocket.',
            });
        };

        this.ws.onmessage = (event) => {
            try {
                const msg = JSON.parse(event.data);
                this.handleSocketMessage(msg);
            } catch (e) {
                console.error('Failed to parse WS message:', e);
            }
        };

        this.ws.onclose = () => {
            console.warn('WebSocket disconnected. Attempting to reconnect in 3s...');
            if (!this.reconnectTimer) {
                this.reconnectTimer = setInterval(() => this.connectWebSocket(), 3000);
            }
        };
    }

    handleSocketMessage(msg) {
        if (msg.type === 'TICKER_UPDATE') {
            if (msg.summary) {
                this.updateUI(msg.summary);
            }
            if (msg.price && this.candleSeries && this.lastCandle) {
                this.lastCandle.close = msg.price;
                this.lastCandle.high = Math.max(this.lastCandle.high, msg.price);
                this.lastCandle.low = Math.min(this.lastCandle.low, msg.price);
                this.candleSeries.update(this.lastCandle);
            }
        } else if (msg.type === 'INITIAL_STATE' || msg.type === 'ORDER_FILLED' || msg.summary) {
            const summary = msg.summary || msg.data;
            if (summary) {
                this.updateUI(summary);
            }
            if (msg.logs) {
                this.renderLogs(msg.logs);
            }
        } else if (msg.type === 'STATUS_CHANGED') {
            this.updateBotStatus(msg.status);
        } else if (msg.type === 'ORDER_PLACED' || msg.type === 'ORDER_CANCELLED') {
            this.addLogEntry({
                timestamp: new Date().toLocaleTimeString(),
                level: msg.type === 'ORDER_PLACED' ? 'INFO' : 'WARNING',
                message: msg.data,
            });
            // Fetch updated snapshot
            this.fetchStatus();
        }
    }

    async fetchStatus() {
        try {
            const res = await fetch('/api/status');
            if (res.ok) {
                const data = await res.json();
                this.updateUI(data);
            }
        } catch (e) {
            console.error('Failed to fetch status:', e);
        }
    }

    // =========================================================================
    // UI RENDERERS
    // =========================================================================
    updateUI(summary) {
        this.state = summary;

        // 1. Header
        document.getElementById('tradingPair').textContent = summary.trading_pair || 'BTC/USD';
        document.getElementById('exchangeName').textContent = summary.exchange ? summary.exchange.toUpperCase() : 'EXNESS';

        const priceElem = document.getElementById('currentPrice');
        const oldPrice = parseFloat(priceElem.getAttribute('data-price') || 0);
        const newPrice = summary.current_price || 0;
        priceElem.textContent = newPrice.toLocaleString('en-US', { minimumFractionDigits: 2 });
        priceElem.setAttribute('data-price', newPrice);
        if (oldPrice > 0 && priceElem) {
            priceElem.style.transition = 'color 0.15s ease';
            priceElem.style.color = newPrice >= oldPrice ? '#00e676' : '#ff5252';
            setTimeout(() => { priceElem.style.color = ''; }, 300);
        }
        this.updateBotStatus(summary.bot_status);
        this.updateBotStatus(summary.bot_status);

        // 2. Metrics
        const balance = summary.balance || {};
        document.getElementById('totalEquity').textContent = `$${(balance.total_value || 10000).toLocaleString('en-US', { minimumFractionDigits: 2 })}`;
        document.getElementById('fiatBalance').textContent = `$${(balance.fiat_balance || 0).toLocaleString('en-US', { minimumFractionDigits: 2 })}`;
        document.getElementById('cryptoBalance').textContent = `${(balance.crypto_balance || 0).toFixed(4)} BTC`;

        const pnl = balance.pnl || 0;
        const pnlPct = balance.pnl_percent || 0;
        const pnlElem = document.getElementById('pnlValue');
        pnlElem.textContent = `${pnl >= 0 ? '+' : ''}$${pnl.toFixed(2)} (${pnlPct >= 0 ? '+' : ''}${pnlPct.toFixed(2)}%)`;
        pnlElem.className = `metric-value ${pnl >= 0 ? 'pnl-positive' : 'pnl-negative'}`;

        const grid = summary.grid || {};
        document.getElementById('gridRange').textContent = `$${(grid.bottom_range || 0).toLocaleString()} - $${(grid.top_range || 0).toLocaleString()}`;
        document.getElementById('activeLevelsCount').textContent = `${grid.num_grids || 0} Levels`;

        const orders = summary.orders || {};
        document.getElementById('openOrdersCount').textContent = `${orders.total_open || 0}`;

        // 3. Update Chart Grid Lines
        this.updateGridLines(grid);

        // 4. Update Tables
        this.renderGridMatrix(grid.levels);
        this.renderOpenOrders(orders.open_orders);
    }

    updateBotStatus(status) {
        const badge = document.getElementById('botStatusBadge');
        if (!badge) return;

        badge.textContent = status;
        badge.className = `status-tag ${status ? status.toLowerCase() : 'stopped'}`;

        const pauseBtn = document.getElementById('btnPause');
        const resumeBtn = document.getElementById('btnResume');
        if (status === 'PAUSED') {
            pauseBtn.style.display = 'none';
            resumeBtn.style.display = 'inline-flex';
        } else {
            pauseBtn.style.display = 'inline-flex';
            resumeBtn.style.display = 'none';
        }
    }

    renderGridMatrix(levels) {
        const tbody = document.getElementById('gridMatrixBody');
        if (!tbody || !levels) return;

        tbody.innerHTML = '';
        const centralPrice = this.state && this.state.grid ? this.state.grid.central_price : 0;

        levels.forEach(lvl => {
            const tr = document.createElement('tr');
            const isBuy = lvl.price < centralPrice;
            const typeLabel = isBuy ? 'BUY' : 'SELL';
            const badgeClass = isBuy ? 'buy' : 'sell';

            tr.innerHTML = `
                <td>$${lvl.price.toLocaleString('en-US', { minimumFractionDigits: 2 })}</td>
                <td><span class="level-badge ${badgeClass}">${typeLabel}</span></td>
                <td>${lvl.state}</td>
                <td>${lvl.orders_count}</td>
            `;
            tbody.appendChild(tr);
        });
    }

    renderOpenOrders(orders) {
        const tbody = document.getElementById('openOrdersBody');
        if (!tbody || !orders) return;

        tbody.innerHTML = '';
        if (orders.length === 0) {
            tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--text-muted); padding: 24px;">No active open orders</td></tr>`;
            return;
        }

        orders.forEach(ord => {
            const tr = document.createElement('tr');
            const isBuy = (ord.side || '').toLowerCase() === 'buy';
            const badgeClass = isBuy ? 'buy' : 'sell';

            tr.innerHTML = `
                <td>${ord.id}</td>
                <td><span class="level-badge ${badgeClass}">${(ord.side || '').toUpperCase()}</span></td>
                <td>$${Number(ord.price).toLocaleString('en-US', { minimumFractionDigits: 2 })}</td>
                <td>${ord.amount}</td>
                <td>${ord.status}</td>
            `;
            tbody.appendChild(tr);
        });
    }

    renderLogs(logs) {
        const feed = document.getElementById('logFeed');
        if (!feed) return;
        feed.innerHTML = '';
        logs.forEach(entry => this.addLogEntry(entry));
    }

    addLogEntry(entry) {
        const feed = document.getElementById('logFeed');
        if (!feed) return;

        const row = document.createElement('div');
        row.className = 'log-entry';
        row.innerHTML = `
            <span class="log-time">${entry.timestamp || ''}</span>
            <span class="log-level ${entry.level || 'INFO'}">[${entry.level || 'INFO'}]</span>
            <span class="log-msg">${entry.message || ''}</span>
        `;
        feed.appendChild(row);
        feed.scrollTop = feed.scrollHeight;
    }

    // =========================================================================
    // EVENT LISTENERS & CONTROL ACTIONS
    // =========================================================================
    initEventListeners() {
        // Tab switching
        const tabGrid = document.getElementById('tabGrid');
        const tabOrders = document.getElementById('tabOrders');
        const viewGrid = document.getElementById('gridMatrixView');
        const viewOrders = document.getElementById('openOrdersView');

        if (tabGrid && tabOrders) {
            tabGrid.addEventListener('click', () => {
                tabGrid.classList.add('active');
                tabOrders.classList.remove('active');
                viewGrid.style.display = 'block';
                viewOrders.style.display = 'none';
            });

            tabOrders.addEventListener('click', () => {
                tabOrders.classList.add('active');
                tabGrid.classList.remove('active');
                viewGrid.style.display = 'none';
                viewOrders.style.display = 'block';
            });
        }

        // Control Buttons
        document.getElementById('btnPause')?.addEventListener('click', () => this.sendControl('pause'));
        document.getElementById('btnResume')?.addEventListener('click', () => this.sendControl('resume'));
        document.getElementById('btnStop')?.addEventListener('click', () => {
            if (confirm('Are you sure you want to STOP the Grid Trading Bot?')) {
                this.sendControl('stop');
            }
        });
    }

    async sendControl(command) {
        try {
            const res = await fetch(`/api/control/${command}`, { method: 'POST' });
            const data = await res.json();
            if (data.success) {
                this.updateBotStatus(data.status);
            }
        } catch (e) {
            console.error(`Failed to send ${command} command:`, e);
        }
    }
}

// Auto bootstrap when DOM loaded
document.addEventListener('DOMContentLoaded', () => {
    window.dashboard = new GridTradingDashboard();
});
