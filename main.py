import json
import sys
import threading
import time
from datetime import datetime
import urllib.request
import urllib.parse
import urllib.error
import os
import smtplib
from email.mime.text import MIMEText
from email.header import Header
import flet as ft

# Configuración y Constantes de Diseño Premium
WINDOW_WIDTH = 1120
WINDOW_HEIGHT = 720
BG_COLOR = "#070C16"         # Slate ultra oscuro
CARD_BG = "#0F192E"          # Slate oscuro
CARD_BORDER = "#1E2E4A"      # Gris azulado de borde
ACCENT_BLUE = "#2563EB"      # Azul real
ACCENT_CYAN = "#06B6D4"      # Cyan
TEXT_PRIMARY = "#F8FAFC"     # Blanco brillante
TEXT_MUTED = "#64748B"       # Gris frío
COLOR_GREEN = "#10B981"      # Verde esmeralda
COLOR_RED = "#EF4444"        # Rojo carmín

# Configuración de Monedas (Persistente y Dinámica)
COINS_CONFIG_FILE = "config_coins.json"
DEFAULT_COINS = {
    "bitcoin": {"symbol": "BTC", "name": "Bitcoin"},
    "ethereum": {"symbol": "ETH", "name": "Ethereum"},
    "oasis-network": {"symbol": "ROSE", "name": "Oasis Network (ROSE)"},
    "solana": {"symbol": "SOL", "name": "Solana"},
    "cardano": {"symbol": "ADA", "name": "Cardano"},
    "ripple": {"symbol": "XRP", "name": "Ripple"},
    "polkadot": {"symbol": "DOT", "name": "Polkadot"},
    "binancecoin": {"symbol": "BNB", "name": "BNB"},
    "dogecoin": {"symbol": "DOGE", "name": "Dogecoin"}
}

def load_coins_config():
    if os.path.exists(COINS_CONFIG_FILE):
        try:
            with open(COINS_CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[Cargar Config] Error leyendo {COINS_CONFIG_FILE}: {e}", file=sys.stderr)
    return DEFAULT_COINS.copy()

def save_coins_config(config):
    try:
        with open(COINS_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"[Guardar Config] Error escribiendo {COINS_CONFIG_FILE}: {e}", file=sys.stderr)

COINS_CONFIG = load_coins_config()

# Configuración de Alertas (Persistente y Dinámica)
ALERTS_CONFIG_FILE = "config_alerts.json"
DEFAULT_ALERTS = {
    "sound_enabled": True,
    "email_enabled": False,
    "email_sender": "",
    "email_password": "",
    "email_recipient": "",
    "whatsapp_enabled": False,
    "whatsapp_phone": "",
    "whatsapp_apikey": "",
    "telegram_enabled": False,
    "telegram_token": "",
    "telegram_chat_id": ""
}

def load_alerts_config():
    if os.path.exists(ALERTS_CONFIG_FILE):
        try:
            with open(ALERTS_CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[Cargar Alertas Config] Error leyendo {ALERTS_CONFIG_FILE}: {e}", file=sys.stderr)
    return DEFAULT_ALERTS.copy()

def save_alerts_config(config):
    try:
        with open(ALERTS_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"[Guardar Alertas Config] Error escribiendo {ALERTS_CONFIG_FILE}: {e}", file=sys.stderr)

ALERTS_CONFIG = load_alerts_config()

# ----------------- APIs y Lógica Cuantitativa -----------------

class CryptoAPI:
    """Clase para interactuar con APIs de criptomonedas (Binance con fallback a CoinGecko)."""
    
    @staticmethod
    def get_prices():
        result = {}
        missing_coins = []
        
        try:
            url = "https://api.binance.com/api/v3/ticker/24hr"
            headers = {"User-Agent": "Mozilla/5.0"}
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as response:
                if response.status == 200:
                    res_json = json.loads(response.read().decode())
                    ticker_map = {item["symbol"]: item for item in res_json if "symbol" in item}
                    
                    for coin_id, cfg in COINS_CONFIG.items():
                        sym = f"{cfg['symbol']}USDT"
                        if sym in ticker_map:
                            item = ticker_map[sym]
                            result[coin_id] = {
                                "usd": float(item.get("lastPrice", 0.0)),
                                "usd_24h_change": float(item.get("priceChangePercent", 0.0))
                            }
                        else:
                            missing_coins.append(coin_id)
        except Exception as binance_err:
            print(f"[Fallback] Binance get_prices falló: {binance_err}. Todos a CoinGecko...", file=sys.stderr)
            missing_coins = list(COINS_CONFIG.keys())
            
        if missing_coins:
            ids = ",".join(missing_coins)
            url = f"https://api.coingecko.com/api/v3/simple/price?ids={ids}&vs_currencies=usd&include_24hr_change=true"
            headers = {"User-Agent": "Mozilla/5.0"}
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=8) as response:
                    if response.status == 200:
                        gecko_data = json.loads(response.read().decode())
                        for coin_id in missing_coins:
                            if coin_id in gecko_data:
                                result[coin_id] = {
                                    "usd": float(gecko_data[coin_id].get("usd", 0.0)),
                                    "usd_24h_change": float(gecko_data[coin_id].get("usd_24h_change", 0.0))
                                }
            except Exception as e:
                if not result:
                    raise Exception(f"Error de red APIs: {str(e)}")
        return result

    @staticmethod
    def get_historical_data(coin_id, days):
        try:
            cfg = COINS_CONFIG.get(coin_id)
            symbol = f"{cfg['symbol']}USDT" if cfg else None
            if symbol:
                if days == "1":
                    interval = "5m"
                    limit = 288
                elif days == "30":
                    interval = "1h"
                    limit = 720
                elif days == "365":
                    interval = "1d"
                    limit = 365
                else:
                    interval = "1h"
                    limit = 24 * int(days) if days.isdigit() else 30
                    
                url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}"
                headers = {"User-Agent": "Mozilla/5.0"}
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=10) as response:
                    if response.status == 200:
                        res_json = json.loads(response.read().decode())
                        return [[item[0], float(item[4])] for item in res_json]
        except Exception as binance_err:
            print(f"[Fallback] Binance klines falló para {coin_id}: {binance_err}. Yendo a CoinGecko...", file=sys.stderr)
            
        url = f"https://api.coingecko.com/api/v3/coins/{coin_id}/market_chart?vs_currency=usd&days={days}"
        headers = {"User-Agent": "Mozilla/5.0"}
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=12) as response:
            if response.status == 200:
                res_json = json.loads(response.read().decode())
                return res_json.get("prices", [])
            else:
                raise Exception(f"HTTP Error {response.status}")

class TechnicalIndicators:
    @staticmethod
    def calculate_ema(prices, period):
        if len(prices) < period:
            period = len(prices)
        if period < 1:
            return [p for p in prices]
        sma = sum(prices[:period]) / period
        ema_list = [sma]
        multiplier = 2 / (period + 1)
        for i in range(period, len(prices)):
            ema_val = (prices[i] * multiplier) + (ema_list[-1] * (1 - multiplier))
            ema_list.append(ema_val)
        return [None] * (period - 1) + ema_list

    @staticmethod
    def calculate_rsi(prices, period=14):
        if len(prices) < period + 1:
            return [50.0] * len(prices)
        gains = []
        losses = []
        for i in range(1, len(prices)):
            diff = prices[i] - prices[i-1]
            gains.append(diff if diff > 0 else 0.0)
            losses.append(-diff if diff < 0 else 0.0)
        avg_gain = sum(gains[:period]) / period
        avg_loss = sum(losses[:period]) / period
        rsi_list = []
        if avg_loss == 0:
            rsi = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi = 100.0 - (100.0 / (1.0 + rs))
        rsi_list.append(rsi)
        for i in range(period, len(gains)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
            if avg_loss == 0:
                rsi = 100.0
            else:
                rs = avg_gain / avg_loss
                rsi = 100.0 - (100.0 / (1.0 + rs))
            rsi_list.append(rsi)
        return [50.0] * period + rsi_list

    @staticmethod
    def calculate_macd(prices):
        if len(prices) < 26:
            return [0.0] * len(prices), [0.0] * len(prices), [0.0] * len(prices)
        ema12 = TechnicalIndicators.calculate_ema(prices, 12)
        ema26 = TechnicalIndicators.calculate_ema(prices, 26)
        macd_line = []
        for i in range(len(prices)):
            if ema12[i] is None or ema26[i] is None:
                macd_line.append(0.0)
            else:
                macd_line.append(ema12[i] - ema26[i])
        signal_line = TechnicalIndicators.calculate_ema(macd_line, 9)
        histogram = []
        for i in range(len(prices)):
            if macd_line[i] is None or signal_line[i] is None:
                histogram.append(0.0)
            else:
                histogram.append(macd_line[i] - signal_line[i])
        return macd_line, signal_line, histogram

class PurePythonDecisionTree:
    def __init__(self, max_depth=3):
        self.max_depth = max_depth
        self.feature = None
        self.threshold = None
        self.left = None
        self.right = None
        self.value = None

    def fit(self, X, y, depth=0):
        n_samples = len(X)
        if n_samples == 0:
            self.value = 0.0
            return
        mean_y = sum(y) / n_samples
        self.value = mean_y
        if depth >= self.max_depth or n_samples < 5:
            return
        n_features = len(X[0])
        best_mse = float('inf')
        best_split = None
        for feat in range(n_features):
            feat_vals = sorted(list(set(row[feat] for row in X)))
            if len(feat_vals) < 2:
                continue
            thresholds = [(feat_vals[i] + feat_vals[i+1])/2.0 for i in range(len(feat_vals)-1)]
            if len(thresholds) > 8:
                step = len(thresholds) // 5
                thresholds = thresholds[::step]
            for thresh in thresholds:
                left_idx = [i for i in range(n_samples) if X[i][feat] <= thresh]
                right_idx = [i for i in range(n_samples) if X[i][feat] > thresh]
                if len(left_idx) < 2 or len(right_idx) < 2:
                    continue
                left_y = [y[i] for i in left_idx]
                right_y = [y[i] for i in right_idx]
                left_mean = sum(left_y) / len(left_y)
                right_mean = sum(right_y) / len(right_y)
                mse_left = sum((val - left_mean)**2 for val in left_y)
                mse_right = sum((val - right_mean)**2 for val in right_y)
                total_mse = mse_left + mse_right
                if total_mse < best_mse:
                    best_mse = total_mse
                    best_split = (feat, thresh, left_idx, right_idx)
        if best_split:
            feat, thresh, left_idx, right_idx = best_split
            self.feature = feat
            self.threshold = thresh
            self.left = PurePythonDecisionTree(max_depth=self.max_depth)
            self.left.fit([X[i] for i in left_idx], [y[i] for i in left_idx], depth + 1)
            self.right = PurePythonDecisionTree(max_depth=self.max_depth)
            self.right.fit([X[i] for i in right_idx], [y[i] for i in right_idx], depth + 1)

    def predict_one(self, x):
        if self.feature is None:
            return self.value
        if x[self.feature] <= self.threshold:
            return self.left.predict_one(x)
        else:
            return self.right.predict_one(x)

class PurePythonRandomForest:
    def __init__(self, n_estimators=3, max_depth=3):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.trees = []

    def fit(self, X, y):
        self.trees = []
        n_samples = len(X)
        if n_samples == 0:
            return
        import random
        random.seed(42)
        for _ in range(self.n_estimators):
            boot_idx = [random.randint(0, n_samples - 1) for _ in range(n_samples)]
            X_boot = [X[idx] for idx in boot_idx]
            y_boot = [y[idx] for idx in boot_idx]
            tree = PurePythonDecisionTree(max_depth=self.max_depth)
            tree.fit(X_boot, y_boot)
            self.trees.append(tree)

    def predict(self, x):
        if not self.trees:
            return 0.0
        preds = [tree.predict_one(x) for tree in self.trees]
        return sum(preds) / len(preds)

def get_feature_importance(forest):
    counts = [0.0, 0.0, 0.0, 0.0]
    def traverse(tree):
        if tree.feature is not None:
            counts[tree.feature] += 1.0
            traverse(tree.left)
            traverse(tree.right)
    for tree in forest.trees:
        traverse(tree)
    total = sum(counts)
    if total == 0:
        return [0.25, 0.25, 0.25, 0.25]
    return [c / total for c in counts]

class FundingAPI:
    @staticmethod
    def get_live_funding(coin_id):
        config = COINS_CONFIG.get(coin_id)
        symbol = f"{config['symbol']}USDT" if config else "BTCUSDT"
        try:
            url = f"https://fapi.binance.com/fapi/v1/premiumIndex?symbol={symbol}"
            headers = {"User-Agent": "Mozilla/5.0"}
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=5) as response:
                if response.status == 200:
                    res_json = json.loads(response.read().decode())
                    funding_rate = float(res_json.get("lastFundingRate", 0.0001))
                    next_funding = int(res_json.get("nextFundingTime", 0))
                    mark_price = float(res_json.get("markPrice", 0.0))
                    index_price = float(res_json.get("indexPrice", 0.0))
                    return funding_rate, next_funding, mark_price, index_price
        except Exception:
            curr_time_ms = int(time.time() * 1000)
            eight_hours_ms = 8 * 60 * 60 * 1000
            next_funding = ((curr_time_ms // eight_hours_ms) + 1) * eight_hours_ms
            simulated_rate = 0.00015 if coin_id == "oasis-network" else 0.00010
            return simulated_rate, next_funding, 0.0, 0.0

class AdvancedPredictiveEngine:
    @staticmethod
    def calculate_zscore(prices_with_timestamps):
        if len(prices_with_timestamps) < 20:
            return {
                "price": 0.0, "sma": 0.0, "std_dev": 0.0, "z_score": 0.0,
                "signal": "NEUTRAL", "confidence": 50, "reason": "Datos históricos insuficientes."
            }
        prices = [p[1] for p in prices_with_timestamps]
        curr_price = prices[-1]
        sma = sum(prices[-20:]) / 20.0
        variance = sum((x - sma)**2 for x in prices[-20:]) / 20.0
        std_dev = variance ** 0.5
        if std_dev == 0:
            std_dev = 1e-8
        z_score = (curr_price - sma) / std_dev
        
        if z_score <= -2.0:
            signal = "COMPRA FUERTE"
            confidence = min(95, int(50 + abs(z_score) * 15))
            reason = f"El precio cotiza a {abs(z_score):.2f} desviaciones estándar por debajo de su media de 20 periodos. Sobreventa extrema, alta probabilidad de rebote técnico."
        elif z_score <= -1.2:
            signal = "COMPRA"
            confidence = int(50 + abs(z_score) * 15)
            reason = f"El precio cotiza a {abs(z_score):.2f} desviaciones estándar por debajo de la media. Sugiere infravaloración estadística moderada."
        elif z_score >= 2.0:
            signal = "VENTA FUERTE"
            confidence = min(95, int(50 + abs(z_score) * 15))
            reason = f"El precio cotiza a {z_score:.2f} desviaciones estándar por encima de su media móvil de 20 periodos. Sobrecompra extrema, alta probabilidad de corrección."
        elif z_score >= 1.2:
            signal = "VENTA"
            confidence = int(50 + abs(z_score) * 15)
            reason = f"El precio cotiza a {z_score:.2f} desviaciones estándar por encima de la media. Sugiere sobrevaloración estadística moderada."
        else:
            signal = "NEUTRAL"
            confidence = 50
            reason = f"El precio fluctúa cerca de su media móvil (Z-Score: {z_score:.2f}). Equilibrio estadístico lateral."
            
        return {
            "price": curr_price, "sma": sma, "std_dev": std_dev, "z_score": z_score,
            "signal": signal, "confidence": confidence, "reason": reason
        }

    @staticmethod
    def calculate_arima(prices_with_timestamps):
        if len(prices_with_timestamps) < 30:
            return {
                "phi": [0.0, 0.0, 0.0], "variance": 0.0, "forecast": [0.0, 0.0, 0.0],
                "expected_change": 0.0, "signal": "NEUTRAL", "confidence": 50,
                "reason": "Datos históricos insuficientes."
            }
        prices = [p[1] for p in prices_with_timestamps]
        curr_price = prices[-1]
        diffs = [prices[i] - prices[i-1] for i in range(1, len(prices))]
        data = diffs[-100:]
        n_data = len(data)
        if n_data < 10:
            return {
                "phi": [0.0, 0.0, 0.0], "variance": 0.0, "forecast": [curr_price]*3,
                "expected_change": 0.0, "signal": "NEUTRAL", "confidence": 50,
                "reason": "Datos históricos insuficientes."
            }
        X = []
        y = []
        for i in range(3, n_data):
            y.append(data[i])
            X.append([data[i-1], data[i-2], data[i-3]])
        N = len(y)
        A = [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
        B = [0.0, 0.0, 0.0]
        for i in range(N):
            for j in range(3):
                B[j] += X[i][j] * y[i]
                for k in range(3):
                    A[j][k] += X[i][j] * X[i][k]
        for j in range(3):
            A[j][j] += 1e-5
        det = (A[0][0] * (A[1][1] * A[2][2] - A[1][2] * A[2][1]) -
               A[0][1] * (A[1][0] * A[2][2] - A[1][2] * A[2][0]) +
               A[0][2] * (A[1][0] * A[2][1] - A[1][1] * A[2][0]))
        if abs(det) < 1e-12:
            phi = [0.3, 0.2, 0.1]
        else:
            det0 = (B[0] * (A[1][1] * A[2][2] - A[1][2] * A[2][1]) -
                    A[0][1] * (B[1] * A[2][2] - A[1][2] * B[2]) +
                    A[0][2] * (B[1] * A[2][1] - A[1][1] * B[2]))
            det1 = (A[0][0] * (B[1] * A[2][2] - A[1][2] * B[2]) -
                    B[0] * (A[1][0] * A[2][2] - A[1][2] * A[2][0]) +
                    A[0][2] * (A[1][0] * B[2] - B[1] * A[2][0]))
            det2 = (A[0][0] * (A[1][1] * B[2] - B[1] * A[2][1]) -
                    A[0][1] * (A[1][0] * B[2] - B[1] * A[2][0]) +
                    B[0] * (A[1][0] * A[2][1] - A[1][1] * B[2]))
            phi = [det0 / det, det1 / det, det2 / det]
        for i in range(3):
            phi[i] = max(-0.95, min(0.95, phi[i]))
        last_diffs = [diffs[-1], diffs[-2], diffs[-3]]
        pred_diffs = []
        for _ in range(3):
            nxt = phi[0]*last_diffs[0] + phi[1]*last_diffs[1] + phi[2]*last_diffs[2]
            pred_diffs.append(nxt)
            last_diffs = [nxt] + last_diffs[:-1]
        forecast_prices = []
        tmp = curr_price
        for d in pred_diffs:
            tmp += d
            forecast_prices.append(tmp)
        expected_change = ((forecast_prices[-1] - curr_price) / curr_price) * 100.0
        rss = sum((y[i] - sum(X[i][j]*phi[j] for j in range(3)))**2 for i in range(N))
        variance = rss / max(1, N - 3)
        
        if expected_change >= 0.25:
            signal, confidence = "COMPRA FUERTE", min(95, int(50 + expected_change * 90))
        elif expected_change >= 0.05:
            signal, confidence = "COMPRA", int(50 + expected_change * 90)
        elif expected_change <= -0.25:
            signal, confidence = "VENTA FUERTE", min(95, int(50 + abs(expected_change) * 90))
        elif expected_change <= -0.05:
            signal, confidence = "VENTA", int(50 + abs(expected_change) * 90)
        else:
            signal, confidence = "NEUTRAL", 50
            
        return {
            "phi": phi, "variance": variance, "forecast": forecast_prices,
            "expected_change": expected_change, "signal": signal, "confidence": confidence,
            "reason": f"El estimador ARIMA(3,1,0) analizó las diferencias: \u03c61={phi[0]:.2f}, \u03c62={phi[1]:.2f}, \u03c63={phi[2]:.2f}. Proyecta cambio de {expected_change:+.3f}% para los próximos 3 intervalos."
        }

    @staticmethod
    def calculate_ml_tree(prices_with_timestamps):
        if len(prices_with_timestamps) < 100:
            return {
                "signal": "NEUTRAL", "confidence": 50, "mse": 0.0, "importance": [0.25]*4,
                "expected_change": 0.0, "reason": "Datos históricos insuficientes para machine learning."
            }
        prices = [p[1] for p in prices_with_timestamps]
        curr_price = prices[-1]
        rsi_hist = TechnicalIndicators.calculate_rsi(prices, 14)
        macd_line, _, hist_line = TechnicalIndicators.calculate_macd(prices)
        ema21_hist = TechnicalIndicators.calculate_ema(prices, 21)
        X = []
        y = []
        start_idx = max(100, len(prices) - 100)
        for i in range(start_idx, len(prices) - 3):
            rsi = rsi_hist[i]
            macd_h = hist_line[i]
            ema21 = ema21_hist[i] if ema21_hist[i] is not None else prices[i]
            ema_gap = ((prices[i] - ema21) / ema21) * 100.0
            momentum = ((prices[i] - prices[i-3]) / prices[i-3]) * 100.0
            target = ((prices[i+3] - prices[i]) / prices[i]) * 100.0
            X.append([rsi, macd_h, ema_gap, momentum])
            y.append(target)
        if len(X) < 15:
            return {
                "signal": "NEUTRAL", "confidence": 50, "mse": 0.0, "importance": [0.25]*4,
                "expected_change": 0.0, "reason": "Datos insuficientes en el rango de entrenamiento."
            }
        forest = PurePythonRandomForest(n_estimators=3, max_depth=3)
        forest.fit(X, y)
        preds = [forest.predict(row) for row in X]
        mse = sum((y[i] - preds[i])**2 for i in range(len(y))) / len(y)
        importance = get_feature_importance(forest)
        curr_rsi = rsi_hist[-1]
        curr_macd_h = hist_line[-1]
        curr_ema21 = ema21_hist[-1] if ema21_hist[-1] is not None else curr_price
        curr_ema_gap = ((curr_price - curr_ema21) / curr_ema21) * 100.0
        curr_mom = ((curr_price - prices[-3]) / prices[-3]) * 100.0
        curr_feat = [curr_rsi, curr_macd_h, curr_ema_gap, curr_mom]
        expected_change = forest.predict(curr_feat)
        
        if expected_change >= 0.25:
            signal, confidence = "COMPRA FUERTE", min(95, int(50 + expected_change * 90))
        elif expected_change >= 0.05:
            signal, confidence = "COMPRA", int(50 + expected_change * 90)
        elif expected_change <= -0.25:
            signal, confidence = "VENTA FUERTE", min(95, int(50 + abs(expected_change) * 90))
        elif expected_change <= -0.05:
            signal, confidence = "VENTA", int(50 + abs(expected_change) * 90)
        else:
            signal, confidence = "NEUTRAL", 50
            
        return {
            "signal": signal, "confidence": confidence, "mse": mse, "importance": importance,
            "expected_change": expected_change,
            "reason": f"Random Forest (3 estimadores) predice retorno de {expected_change:+.3f}% para los próximos 3 intervalos con MSE de {mse:.5f}."
        }

    @staticmethod
    def calculate_funding(coin_id):
        funding_rate, next_funding_time, mark_price, index_price = FundingAPI.get_live_funding(coin_id)
        apy_nominal = funding_rate * 3 * 365 * 100.0
        apy_compound = ((1 + funding_rate) ** (3 * 365) - 1) * 100.0
        
        if apy_nominal >= 12.0:
            signal, confidence = "OPORTUNIDAD EXCELENTE", 90
            reason = f"Financiación de {funding_rate*100.0:.4f}% proyecta APY nominal de {apy_nominal:.2f}%. Estrategia Delta-Neutral recomendada."
        elif apy_nominal >= 6.0:
            signal, confidence = "OPORTUNIDAD BUENA", 75
            reason = f"Financiación de {funding_rate*100.0:.4f}% proyecta APY nominal de {apy_nominal:.2f}%. Arbitraje rentable de bajo riesgo."
        elif apy_nominal >= 0.0:
            signal, confidence = "RETORNO BAJO", 50
            reason = f"Tasa modesta ({funding_rate*100.0:.4f}%). APY de {apy_nominal:.2f}%. Podría no compensar fees de transacción."
        else:
            signal, confidence = "ARBITRAJE INVERSO", 65
            reason = f"Tasa negativa ({funding_rate*100.0:.4f}%). APY nominal: {apy_nominal:.2f}%. Considerar arbitraje inverso."
            
        return {
            "funding_rate": funding_rate, "next_funding_time": next_funding_time,
            "mark_price": mark_price, "index_price": index_price,
            "apy_nominal": apy_nominal, "apy_compound": apy_compound,
            "signal": signal, "confidence": confidence, "reason": reason
        }

class ConsensusEngine:
    @staticmethod
    def _signal_to_score(sig):
        if sig in ["COMPRA FUERTE", "OPORTUNIDAD EXCELENTE"]: return 2.0
        if sig in ["COMPRA", "OPORTUNIDAD BUENA"]: return 1.0
        if sig in ["VENTA FUERTE", "ARBITRAJE INVERSO"]: return -2.0
        if sig in ["VENTA", "RETORNO BAJO"]: return -1.0
        return 0.0

    @staticmethod
    def _score_to_signal(score):
        if score >= 1.3: return "COMPRA FUERTE"
        if score >= 0.4: return "COMPRA"
        if score <= -1.3: return "VENTA FUERTE"
        if score <= -0.4: return "VENTA"
        return "NEUTRAL"

    @staticmethod
    def calculate(results, coin_id):
        sig_6h = results.get("6h", {}).get("signal", "NEUTRAL")
        sig_zs = results.get("zscore", {}).get("signal", "NEUTRAL")
        sig_ar = results.get("arima", {}).get("signal", "NEUTRAL")
        score_6h = ConsensusEngine._signal_to_score(sig_6h)
        score_zs = ConsensusEngine._signal_to_score(sig_zs)
        score_ar = ConsensusEngine._signal_to_score(sig_ar)
        short_score = (score_6h * 0.40) + (score_zs * 0.35) + (score_ar * 0.25)
        short_sig = ConsensusEngine._score_to_signal(short_score)
        conf_6h = results.get("6h", {}).get("confidence", 50)
        conf_zs = results.get("zscore", {}).get("confidence", 50)
        conf_ar = results.get("arima", {}).get("confidence", 50)
        short_conf = int((conf_6h * 0.40) + (conf_zs * 0.35) + (conf_ar * 0.25))
        
        short_reason = f"Corto plazo (24h) es {short_sig}. "
        if short_sig in ["COMPRA FUERTE", "COMPRA"]:
            short_reason += "Confluencia rápida de medias y reversión de sobreventa (Z-Score) se alinean al alza."
        elif short_sig in ["VENTA FUERTE", "VENTA"]:
            short_reason += "Sobrecompra extrema y momentum bajista acelerado en osciladores rápidos."
        else:
            short_reason += "Equilibrio técnico sin desviaciones estadísticas o tendencias definidas."

        sig_24h = results.get("24h", {}).get("signal", "NEUTRAL")
        sig_ml = results.get("ml_tree", {}).get("signal", "NEUTRAL")
        score_24h = ConsensusEngine._signal_to_score(sig_24h)
        score_ml = ConsensusEngine._signal_to_score(sig_ml)
        med_score = (score_24h * 0.50) + (score_ml * 0.50)
        med_sig = ConsensusEngine._score_to_signal(med_score)
        conf_24h = results.get("24h", {}).get("confidence", 50)
        conf_ml = results.get("ml_tree", {}).get("confidence", 50)
        med_conf = int((conf_24h * 0.50) + (conf_ml * 0.50))
        
        med_reason = f"Mediano plazo (48h) es {med_sig}. "
        if med_sig in ["COMPRA FUERTE", "COMPRA"]:
            med_reason += "El Random Forest ML respalda la confluencia macro horaria del Ribbon."
        elif med_sig in ["VENTA FUERTE", "VENTA"]:
            med_reason += "Agotamiento severo del impulso de compra detectado por el ajuste de machine learning."
        else:
            med_reason += "Estabilidad de precios y proyección de baja varianza en árboles de decisión."

        sig_1w = results.get("1w", {}).get("signal", "NEUTRAL")
        sig_fd = results.get("funding", {}).get("signal", "NEUTRAL")
        score_1w = ConsensusEngine._signal_to_score(sig_1w)
        score_fd = ConsensusEngine._signal_to_score(sig_fd)
        long_score = (score_1w * 0.70) + (score_fd * 0.30)
        long_sig = ConsensusEngine._score_to_signal(long_score)
        conf_1w = results.get("1w", {}).get("confidence", 50)
        conf_fd = results.get("funding", {}).get("confidence", 50)
        long_conf = int((conf_1w * 0.70) + (conf_fd * 0.30))
        
        long_reason = f"Largo plazo (7-15 días) es {long_sig}. "
        if long_sig in ["COMPRA FUERTE", "COMPRA"]:
            long_reason += "Estructura macro semanal alcista apoyada por financiación pasiva positiva."
        elif long_sig in ["VENTA FUERTE", "VENTA"]:
            long_reason += "Estructura macro bajista y dominancia de vendedores con tasas de financiación de arbitraje inverso."
        else:
            long_reason += "Consolidación distributiva y tasas de financiación estables sin anomalías."

        global_score = (short_score * 0.40) + (med_score * 0.35) + (long_score * 0.25)
        global_sig = ConsensusEngine._score_to_signal(global_score)
        
        if global_score >= 1.3:
            strategy = "COMPRA FUERTE (ACUMULACIÓN AGRESIVA). Confluencia alcista unificada. Buscar longs apalancados con stop en la EMA-55 o compras Spot recurrentes."
        elif global_score >= 0.4:
            strategy = "COMPRA MODERADA. Sesgo alcista general con ligeras divergencias de corto plazo. Comprar en retrocesos técnicos cerca del Z-Score -1.2 o EMA-21."
        elif global_score <= -1.3:
            strategy = "VENTA FUERTE (COBERTURA). Estructura macro bajista unificada. Reducir posiciones spot, tomar beneficios o cubrir portafolios con posiciones cortas (shorts)."
        elif global_score <= -0.4:
            strategy = "VENTA MODERADA (TOMA DE BENEFICIOS). Sesgo bajista en curso. Aconsejable tomar ganancias parciales y evitar abrir longs hasta sobreventa de corto plazo."
        else:
            strategy = "NEUTRALIDAD COMPLETA (RANGO LATERAL). Sin directriz clara. Trading de rango (comprar soporte Z-Score -1.5 y vender resistencia +1.5) o arbitraje delta-neutral."

        return {
            "short_sig": short_sig, "short_conf": short_conf, "short_reason": short_reason,
            "med_sig": med_sig, "med_conf": med_conf, "med_reason": med_reason,
            "long_sig": long_sig, "long_conf": long_conf, "long_reason": long_reason,
            "global_score": global_score, "global_sig": global_sig, "strategy": strategy
        }

class PredictiveEngine:
    @staticmethod
    def analyze(prices_with_timestamps, coin_name, timeframe_label):
        if len(prices_with_timestamps) < 100:
            return {
                "signal": "NEUTRAL", "confidence": 50,
                "reason": "Insuficientes datos históricos para análisis cuantitativo.",
                "ema9": 0.0, "ema21": 0.0, "ema55": 0.0, "ema100": 0.0,
                "rsi": 50.0, "macd_val": 0.0, "signal_val": 0.0, "histogram": 0.0,
                "ribbon_status": "NEUTRAL", "macd_status": "NEUTRAL"
            }
        prices = [p[1] for p in prices_with_timestamps]
        curr_price = prices[-1]
        ema9_hist = TechnicalIndicators.calculate_ema(prices, 9)
        ema21_hist = TechnicalIndicators.calculate_ema(prices, 21)
        ema55_hist = TechnicalIndicators.calculate_ema(prices, 55)
        ema100_hist = TechnicalIndicators.calculate_ema(prices, 100)
        ema9 = ema9_hist[-1]
        ema21 = ema21_hist[-1]
        ema55 = ema55_hist[-1]
        ema100 = ema100_hist[-1]
        
        macd_line, signal_line, histogram = TechnicalIndicators.calculate_macd(prices)
        curr_macd = macd_line[-1]
        curr_signal = signal_line[-1]
        curr_hist = histogram[-1]
        prev_hist = histogram[-2] if len(histogram) > 1 else 0.0
        rsi_hist = TechnicalIndicators.calculate_rsi(prices, 14)
        rsi = rsi_hist[-1]
        
        score = 0.0
        if ema9 > ema21 and ema21 > ema55:
            score += 3.0
            ribbon_status = "ALCISTA"
        elif ema9 < ema21 and ema21 < ema55:
            score -= 3.0
            ribbon_status = "BAJISTA"
        else:
            ribbon_status = "NEUTRAL"
            score += 1.0 if ema9 > ema21 else -1.0
            
        score += 1.5 if curr_price > ema100 else -1.5
        
        if curr_hist > 0:
            macd_status = "IMPULSO (+)"
            score += 3.0 if curr_hist > prev_hist else 1.0
        else:
            macd_status = "DEBILITADO (-)"
            score += -3.0 if curr_hist < prev_hist else -1.0
            
        score += 0.5 if curr_macd > curr_signal else -0.5
        
        if rsi < 30:
            score += 2.0
        elif rsi > 70:
            score -= 2.0
        else:
            score += 0.5 if rsi > 52 else -0.5
            
        if score >= 5.5: signal = "COMPRA FUERTE"
        elif score >= 1.5: signal = "COMPRA"
        elif score <= -5.5: signal = "VENTA FUERTE"
        elif score <= -1.5: signal = "VENTA"
        else: signal = "NEUTRAL"
        
        confidence = min(95, max(50, 50 + int(abs(score) * 4.5)))
        
        reasons = []
        if ribbon_status == "ALCISTA":
            reasons.append("Ribbon alineado al alza.")
        elif ribbon_status == "BAJISTA":
            reasons.append("Ribbon en cascada bajista.")
        else:
            reasons.append("Ribbon comprimido en consolidación.")
            
        reasons.append("Precio sobre la EMA-100 macro." if curr_price > ema100 else "Precio bajo la EMA-100 de resistencia.")
        reasons.append("MACD acelerando momentum alcista." if curr_hist > 0 and curr_hist > prev_hist else ("MACD acelerando presión vendedora." if curr_hist < 0 and curr_hist < prev_hist else "MACD con pérdida de fuerza."))
        reasons.append(f"RSI en sobrecompra ({rsi:.1f})." if rsi > 70 else (f"RSI en sobreventa ({rsi:.1f})." if rsi < 30 else f"RSI estable en {rsi:.1f}."))
        
        return {
            "signal": signal, "confidence": confidence, "reason": " ".join(reasons),
            "ema9": ema9, "ema21": ema21, "ema55": ema55, "ema100": ema100,
            "rsi": rsi, "macd_val": curr_macd, "signal_val": curr_signal, "histogram": curr_hist,
            "ribbon_status": ribbon_status, "macd_status": macd_status
        }

# ----------------- Estructura de la Aplicación Flet -----------------

class AppState:
    def __init__(self):
        self.selected_coin = "bitcoin"
        self.showing_detail = False  # Para modo responsive en móviles
        self.time_left = 60
        self.is_fetching = False
        self.active_tab = "chart"  # "chart" o "technical"
        self.active_tech_subtab = "consensus"
        self.realtime_history = {}
        self.cached_analysis = {}
        self.last_alerted_signals = {}
        self.prices_data = {}  # {coin_id: {"price": x, "change": y}}
        self.historical_data = {}  # {coin_id: [(timestamp, price), ...]}
        self.show_ema = True
        self.show_zscore = True
        self.show_arima = True
        self.timeframe = "24h"

        for coin_id in COINS_CONFIG:
            self.realtime_history[coin_id] = []
            self.cached_analysis[coin_id] = {}

def main(page: ft.Page):
    # Configuración de página
    page.title = "Crypto Intelligence & Predictive Dashboard"
    page.bgcolor = BG_COLOR
    page.padding = 10
    page.theme_mode = ft.ThemeMode.DARK
    
    # Fuentes personalizadas
    page.fonts = {
        "Segoe UI": "https://github.com/google/fonts/raw/main/apache/roboto/static/Roboto-Medium.ttf"
    }
    page.theme = ft.Theme(font_family="Segoe UI")
    
    state = AppState()
    
    # Declaración de componentes de UI
    sidebar_cards_container = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=10, expand=True)
    status_text = ft.Text("Inicializando...", color=TEXT_MUTED, size=13)
    timer_progress = ft.ProgressBar(value=1.0, color=ACCENT_BLUE, bgcolor="#13213A", height=3)
    
    # Elementos del header de la moneda seleccionada
    selected_coin_title = ft.Text("Bitcoin", size=24, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)
    selected_coin_price = ft.Text("$0.00", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)
    selected_coin_change = ft.Text("0.00%", size=14, weight=ft.FontWeight.BOLD, color=COLOR_GREEN)
    selected_coin_pill = ft.Container(
        content=ft.Text("NEUTRAL", size=11, weight=ft.FontWeight.BOLD, color="white"),
        bgcolor="#1E2E4A",
        padding=ft.padding.symmetric(horizontal=10, vertical=4),
        border_radius=15
    )
    
    # Botón de retroceso para celulares
    back_button = ft.IconButton(
        icon=ft.icons.ARROW_BACK,
        icon_color=TEXT_PRIMARY,
        icon_size=24,
        visible=False,
        on_click=lambda _: go_back_to_list()
    )
    
    # Contenedor del gráfico y pestañas
    chart_view = ft.Container(expand=True)
    technical_view = ft.Container(expand=True)
    right_header = ft.Row(
        controls=[
            back_button,
            selected_coin_title,
            selected_coin_price,
            selected_coin_change,
            selected_coin_pill
        ],
        alignment=ft.MainAxisAlignment.START,
        spacing=10
    )
    
    right_tab_selector = ft.Tabs(
        selected_index=0,
        tabs=[
            ft.Tab(text="Gráfico Interactivo", icon=ft.icons.SHOW_CHART),
            ft.Tab(text="Análisis Cuantitativo", icon=ft.icons.ANALYTICS)
        ],
        on_change=lambda e: on_main_tab_change(e.control.selected_index)
    )
    
    # Gráficos y controles
    indicator_ema_btn = ft.ElevatedButton("EMA Ribbon", color="white", bgcolor=ACCENT_BLUE, on_click=lambda _: toggle_indicator("ema"))
    indicator_zscore_btn = ft.ElevatedButton("Z-Score Bands", color="white", bgcolor=ACCENT_CYAN, on_click=lambda _: toggle_indicator("zscore"))
    indicator_arima_btn = ft.ElevatedButton("ARIMA Proj.", color="white", bgcolor="#A855F7", on_click=lambda _: toggle_indicator("arima"))
    
    tf_1m_btn = ft.ElevatedButton("1 Min", bgcolor="#1E2D4A", color=TEXT_PRIMARY, on_click=lambda _: change_timeframe("1m"))
    tf_24h_btn = ft.ElevatedButton("24h", bgcolor=ACCENT_BLUE, color="white", on_click=lambda _: change_timeframe("24h"))
    tf_30d_btn = ft.ElevatedButton("30d", bgcolor="#1E2D4A", color=TEXT_PRIMARY, on_click=lambda _: change_timeframe("30d"))
    tf_1y_btn = ft.ElevatedButton("1 Año", bgcolor="#1E2D4A", color=TEXT_PRIMARY, on_click=lambda _: change_timeframe("1y"))
    
    chart_controls_row = ft.Row(
        controls=[
            ft.Row(controls=[indicator_ema_btn, indicator_zscore_btn, indicator_arima_btn], spacing=5),
            ft.Row(controls=[tf_1m_btn, tf_24h_btn, tf_30d_btn, tf_1y_btn], spacing=5)
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN
    )
    
    chart_container = ft.Container(
        content=ft.ProgressRing(),
        alignment=ft.alignment.center,
        bgcolor=CARD_BG,
        border=ft.border.all(1, CARD_BORDER),
        border_radius=10,
        padding=15,
        expand=True
    )
    
    chart_view_content = ft.Column(
        controls=[chart_controls_row, chart_container],
        expand=True,
        spacing=10
    )
    
    # Pestañas del Panel Técnico
    tech_tab_content = ft.Container(expand=True)
    
    def on_tech_tab_change(e):
        tabs_map = ["consensus", "zscore", "arima", "ml", "funding"]
        state.active_tech_subtab = tabs_map[e.control.selected_index]
        draw_technical_subtab()
        
    tech_tab_selector = ft.Tabs(
        selected_index=0,
        tabs=[
            ft.Tab(text="Consenso"),
            ft.Tab(text="Z-Score"),
            ft.Tab(text="ARIMA"),
            ft.Tab(text="M. Learning"),
            ft.Tab(text="Tasa Financiación")
        ],
        on_change=on_tech_tab_change
    )
    
    technical_view_content = ft.Column(
        controls=[tech_tab_selector, tech_tab_content],
        expand=True,
        spacing=10
    )
    
    # Contenedores principales del Layout
    left_pane = ft.Column(
        controls=[
            ft.Row(
                controls=[
                    ft.Column([
                        ft.Text("Crypto Intelligence", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ft.Text("Monitoreo de precios y predicciones", size=11, color=TEXT_MUTED)
                    ]),
                    ft.IconButton(ft.icons.ADD_CIRCLE, icon_color=ACCENT_CYAN, icon_size=28, on_click=lambda _: show_manage_coins_modal())
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN
            ),
            sidebar_cards_container,
            ft.Divider(color=CARD_BORDER, height=1),
            ft.Row(
                controls=[
                    status_text,
                    ft.Row([
                        ft.IconButton(ft.icons.REFRESH, icon_color=ACCENT_BLUE, on_click=lambda _: trigger_update()),
                        ft.IconButton(ft.icons.NOTIFICATIONS, icon_color="#A855F7", on_click=lambda _: show_alerts_modal())
                    ])
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN
            ),
            timer_progress
        ],
        spacing=12,
        expand=True
    )
    
    right_pane = ft.Column(
        controls=[
            right_header,
            right_tab_selector,
            chart_view,
            technical_view
        ],
        spacing=12,
        expand=True
    )
    
    # Envolturas del Layout
    left_wrapper = ft.Container(content=left_pane, padding=10, bgcolor=BG_COLOR)
    right_wrapper = ft.Container(content=right_pane, padding=10, bgcolor=BG_COLOR, expand=True)
    
    main_layout = ft.Row(
        controls=[left_wrapper, right_wrapper],
        spacing=10,
        expand=True
    )
    
    page.add(main_layout)
    
    # ----------------- Funciones de Navegación Responsive -----------------
    
    def adjust_layout():
        if page.width < 800:
            # Vista móvil
            if state.showing_detail:
                left_wrapper.visible = False
                right_wrapper.visible = True
                back_button.visible = True
            else:
                left_wrapper.visible = True
                right_wrapper.visible = False
                back_button.visible = False
            left_wrapper.width = page.width - 20
        else:
            # Vista escritorio
            left_wrapper.visible = True
            left_wrapper.width = 350
            right_wrapper.visible = True
            back_button.visible = False
        page.update()
        
    page.on_resize = lambda e: adjust_layout()
    
    def go_back_to_list():
        state.showing_detail = False
        adjust_layout()
        
    def select_coin(coin_id):
        state.selected_coin = coin_id
        state.showing_detail = True
        
        cfg = COINS_CONFIG.get(coin_id, {"symbol": coin_id.upper(), "name": coin_id.title()})
        selected_coin_title.value = cfg["name"]
        
        # Actualizar visualización del precio
        if coin_id in state.prices_data:
            price = state.prices_data[coin_id]["price"]
            change = state.prices_data[coin_id]["change"]
            price_str = f"${price:,.2f}" if price >= 1.0 else f"${price:,.5f}"
            selected_coin_price.value = price_str
            selected_coin_change.value = f"{change:+.2f}%"
            selected_coin_change.color = COLOR_GREEN if change >= 0 else COLOR_RED
            
        # Cargar predicciones y datos del gráfico
        load_predictions(coin_id)
        load_chart_data(coin_id)
        
        # Seleccionar tarjeta en sidebar
        draw_sidebar_cards()
        adjust_layout()

    # ----------------- Hilos y Fetching de Datos -----------------
    
    def trigger_update():
        if state.is_fetching:
            return
        state.is_fetching = True
        status_text.value = "Actualizando..."
        status_text.color = ACCENT_BLUE
        page.update()
        
        threading.Thread(target=fetch_data_thread, daemon=True).start()
        
    def fetch_data_thread():
        try:
            data = CryptoAPI.get_prices()
            page.run_threadsafe(lambda: on_fetch_success(data))
        except Exception as e:
            page.run_threadsafe(lambda: on_fetch_error(str(e)))
            
    def on_fetch_success(data):
        state.is_fetching = False
        state.time_left = 60
        now_str = datetime.now().strftime("%H:%M:%S")
        status_text.value = f"Actualizado: {now_str}"
        status_text.color = COLOR_GREEN
        
        now_ms = time.time() * 1000.0
        
        for coin_id in list(COINS_CONFIG.keys()):
            if coin_id in data:
                price = data[coin_id]["usd"]
                change = data[coin_id]["usd_24h_change"]
                state.prices_data[coin_id] = {"price": price, "change": change}
                
                # Guardar historial en tiempo real
                if coin_id not in state.realtime_history:
                    state.realtime_history[coin_id] = []
                state.realtime_history[coin_id].append((now_ms, price))
                if len(state.realtime_history[coin_id]) > 60:
                    state.realtime_history[coin_id].pop(0)
                    
        # Actualizar precio de la moneda activa
        if state.selected_coin in state.prices_data:
            price = state.prices_data[state.selected_coin]["price"]
            change = state.prices_data[state.selected_coin]["change"]
            price_str = f"${price:,.2f}" if price >= 1.0 else f"${price:,.5f}"
            selected_coin_price.value = price_str
            selected_coin_change.value = f"{change:+.2f}%"
            selected_coin_change.color = COLOR_GREEN if change >= 0 else COLOR_RED
            
        # Re-dibujar sidebar
        draw_sidebar_cards()
        
        # Si estamos en timeframe de 1 Min, actualizar gráfico al vuelo
        if state.timeframe == "1m":
            draw_chart()
            
        page.update()
        
    def on_fetch_error(error_msg):
        state.is_fetching = False
        status_text.value = "Error de red"
        status_text.color = COLOR_RED
        page.update()

    # ----------------- Hilos de Predicción Cuantitativa -----------------
    
    def load_predictions(coin_id):
        selected_coin_pill.bgcolor = "#13213A"
        selected_coin_pill.content.value = "CALCULANDO..."
        page.update()
        threading.Thread(target=fetch_predictions_thread, args=(coin_id,), daemon=True).start()
        
    def fetch_predictions_thread(coin_id):
        try:
            # 1. Obtener históricos para cálculo (ej: 30 días para alimentar ARIMA y RandomForest)
            hist = CryptoAPI.get_historical_data(coin_id, "30")
            
            # Obtener datos de la moneda
            cfg = COINS_CONFIG.get(coin_id, {"name": coin_id.title()})
            coin_name = cfg["name"]
            
            # 2. Computar indicadores rápidos (6 Horas), mediano (24 Horas) y largo (1 Semana)
            res_6h = PredictiveEngine.analyze(hist[-72:], coin_name, "6h")
            res_24h = PredictiveEngine.analyze(hist[-288:], coin_name, "24h")
            res_1w = PredictiveEngine.analyze(hist, coin_name, "1w")
            
            # 3. Motores Cuantitativos Específicos
            res_zscore = AdvancedPredictiveEngine.calculate_zscore(hist)
            res_arima = AdvancedPredictiveEngine.calculate_arima(hist)
            res_ml = AdvancedPredictiveEngine.calculate_ml_tree(hist)
            res_funding = AdvancedPredictiveEngine.calculate_funding(coin_id)
            
            # 4. Consolidación de Consenso General
            sub_results = {
                "6h": res_6h, "24h": res_24h, "1w": res_1w,
                "zscore": res_zscore, "arima": res_arima, "ml_tree": res_ml, "funding": res_funding
            }
            consensus = ConsensusEngine.calculate(sub_results, coin_id)
            
            # Construir objeto completo de análisis
            analysis_result = {
                "6h": res_6h, "24h": res_24h, "1w": res_1w,
                "zscore": res_zscore, "arima": res_arima, "ml_tree": res_ml,
                "funding": res_funding, "consensus": consensus
            }
            
            page.run_threadsafe(lambda: on_predictions_success(coin_id, analysis_result))
        except Exception as e:
            page.run_threadsafe(lambda: on_predictions_error(coin_id, str(e)))
            
    def on_predictions_success(coin_id, results):
        state.cached_analysis[coin_id] = results
        
        if state.selected_coin == coin_id:
            # Actualizar píldora de veredicto
            verdict = results["consensus"]["global_sig"]
            selected_coin_pill.content.value = verdict
            
            if verdict == "COMPRA FUERTE":
                selected_coin_pill.bgcolor = COLOR_GREEN
            elif verdict == "COMPRA":
                selected_coin_pill.bgcolor = ft.colors.with_opacity(0.6, COLOR_GREEN)
            elif verdict == "VENTA FUERTE":
                selected_coin_pill.bgcolor = COLOR_RED
            elif verdict == "VENTA":
                selected_coin_pill.bgcolor = ft.colors.with_opacity(0.6, COLOR_RED)
            else:
                selected_coin_pill.bgcolor = "#1E2E4A"
                
            draw_technical_subtab()
            
            # Si el gráfico necesita dibujar ARIMA, forzar redibujo
            if state.show_arima:
                draw_chart()
                
        # Lanzar notificaciones/alertas
        trigger_alerts(coin_id, results["consensus"]["global_sig"], results)
        page.update()
        
    def on_predictions_error(coin_id, error_msg):
        print(f"[ERROR ANÁLISIS] {coin_id}: {error_msg}", file=sys.stderr)
        if state.selected_coin == coin_id:
            selected_coin_pill.content.value = "ERROR"
            selected_coin_pill.bgcolor = ft.colors.RED_900
            tech_tab_content.content = ft.Container(
                content=ft.Text(f"Error procesando algoritmos cuantitativos:\n{error_msg}", color=COLOR_RED),
                alignment=ft.alignment.center,
                padding=20
            )
            page.update()

    # ----------------- Lógica de Notificaciones -----------------
    
    def trigger_alerts(coin_id, sig, results):
        # Evitar spam de alertas seguidas con la misma señal
        last_sig = state.last_alerted_signals.get(coin_id)
        if last_sig == sig:
            return
        state.last_alerted_signals[coin_id] = sig
        
        cfg = COINS_CONFIG.get(coin_id, {"symbol": coin_id.upper(), "name": coin_id.title()})
        coin_name = cfg["name"]
        coin_symbol = cfg["symbol"]
        
        price = results.get("zscore", {}).get("price", 0.0)
        if price == 0.0:
            price = results.get("6h", {}).get("ema9", 0.0)
        price_str = f"${price:,.2f}" if price >= 1.0 else f"${price:,.5f}"
        strategy = results.get("consensus", {}).get("strategy", "")
        
        subject = f"⚠️ ALERTA QUANT: {sig} para {coin_symbol}"
        body = (
            f"=== ALERTA DE MERCADO CRYPTO ===\n"
            f"Activo: {coin_name} ({coin_symbol})\n"
            f"Señal Cuantitativa: {sig}\n"
            f"Precio Actual: {price_str}\n"
            f"Estrategia:\n{strategy}\n"
        )
        
        # Sonido (Solo si es Desktop Windows)
        if ALERTS_CONFIG.get("sound_enabled", True):
            try:
                import winsound
                winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)
            except Exception:
                pass
                
        # Email
        if ALERTS_CONFIG.get("email_enabled", False) and ALERTS_CONFIG.get("email_sender"):
            threading.Thread(target=send_email_async, args=(subject, body), daemon=True).start()
            
        # WhatsApp
        if ALERTS_CONFIG.get("whatsapp_enabled", False) and ALERTS_CONFIG.get("whatsapp_phone"):
            wa_message = f"⚠️ *ALERTA QUANT: {sig}*\n\n🪙 *Activo:* {coin_name}\n💵 *Precio:* {price_str}\n🎯 *Estrategia:* {strategy}"
            threading.Thread(target=send_whatsapp_async, args=(wa_message,), daemon=True).start()
            
        # Telegram
        if ALERTS_CONFIG.get("telegram_enabled", False) and ALERTS_CONFIG.get("telegram_token"):
            tg_message = f"⚠️ *ALERTA QUANT: {sig}*\n\n🪙 *Activo:* {coin_name}\n💵 *Precio:* {price_str}\n🎯 *Estrategia:* {strategy}"
            threading.Thread(target=send_telegram_async, args=(tg_message,), daemon=True).start()
            
    def send_email_async(subject, body):
        try:
            sender = ALERTS_CONFIG.get("email_sender")
            password = ALERTS_CONFIG.get("email_password")
            recipient = ALERTS_CONFIG.get("email_recipient") or sender
            msg = MIMEText(body, "plain", "utf-8")
            msg["Subject"] = Header(subject, "utf-8")
            msg["From"] = sender
            msg["To"] = recipient
            server = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10)
            server.login(sender, password)
            server.sendmail(sender, [recipient], msg.as_string())
            server.quit()
        except Exception as e:
            print(f"[ALERTA EMAIL] Error: {e}", file=sys.stderr)
            
    def send_whatsapp_async(message):
        try:
            phone = ALERTS_CONFIG.get("whatsapp_phone").strip()
            apikey = ALERTS_CONFIG.get("whatsapp_apikey").strip()
            encoded_text = urllib.parse.quote(message)
            url = f"https://api.callmebot.com/whatsapp.php?phone={phone}&text={encoded_text}&apikey={apikey}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as response:
                pass
        except Exception as e:
            print(f"[ALERTA WHATSAPP] Error: {e}", file=sys.stderr)

    def send_telegram_async(message):
        try:
            token = ALERTS_CONFIG.get("telegram_token", "").strip()
            chat_id = ALERTS_CONFIG.get("telegram_chat_id", "").strip()
            encoded_text = urllib.parse.quote(message)
            url = f"https://api.telegram.org/bot{token}/sendMessage?chat_id={chat_id}&text={encoded_text}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as response:
                pass
        except Exception as e:
            print(f"[ALERTA TELEGRAM] Error: {e}", file=sys.stderr)

    # ----------------- Carga del Gráfico Histórico -----------------
    
    def load_chart_data(coin_id):
        chart_container.content = ft.ProgressRing(color=ACCENT_BLUE)
        page.update()
        
        # En timeframe de 1 Minuto, usamos el caché local de tiempo real
        if state.timeframe == "1m":
            draw_chart()
            return
            
        threading.Thread(target=fetch_historical_thread, args=(coin_id, state.timeframe), daemon=True).start()
        
    def fetch_historical_thread(coin_id, tf):
        days_map = {"24h": "1", "30d": "30", "1y": "365"}
        days = days_map.get(tf, "1")
        try:
            data = CryptoAPI.get_historical_data(coin_id, days)
            page.run_threadsafe(lambda: on_historical_success(coin_id, data))
        except Exception as e:
            page.run_threadsafe(lambda: on_historical_error(str(e)))
            
    def on_historical_success(coin_id, data):
        state.historical_data[coin_id] = data
        if state.selected_coin == coin_id:
            draw_chart()
            
    def on_historical_error(error_msg):
        chart_container.content = ft.Container(
            content=ft.Text(f"Error cargando histórico:\n{error_msg}", color=COLOR_RED),
            alignment=ft.alignment.center
        )
        page.update()

    # ----------------- Renderizado del Gráfico (LineChart) -----------------
    
    def draw_chart():
        coin_id = state.selected_coin
        
        # Obtener los puntos de datos
        if state.timeframe == "1m":
            pts = state.realtime_history.get(coin_id, [])
        else:
            pts = state.historical_data.get(coin_id, [])
            
        if not pts or len(pts) < 2:
            chart_container.content = ft.Container(
                content=ft.Text("Esperando datos en tiempo real (1m) o cargando históricos...", color=TEXT_MUTED),
                alignment=ft.alignment.center
            )
            page.update()
            return
            
        prices = [p[1] for p in pts]
        n = len(prices)
        
        # Calcular Indicadores Técnicos para dibujar
        ema9 = TechnicalIndicators.calculate_ema(prices, 9) if n >= 9 else [None]*n
        ema21 = TechnicalIndicators.calculate_ema(prices, 21) if n >= 21 else [None]*n
        ema55 = TechnicalIndicators.calculate_ema(prices, 55) if n >= 55 else [None]*n
        ema100 = TechnicalIndicators.calculate_ema(prices, 100) if n >= 100 else [None]*n
        
        # Bandas Bollinger (Z-Score)
        sma20 = []
        upper_band = []
        lower_band = []
        for i in range(n):
            if i < 19:
                sma20.append(None)
                upper_band.append(None)
                lower_band.append(None)
            else:
                w = prices[i-19 : i+1]
                avg = sum(w) / 20.0
                std = (sum((x - avg)**2 for x in w) / 20.0) ** 0.5
                sma20.append(avg)
                upper_band.append(avg + 2.0 * std)
                lower_band.append(avg - 2.0 * std)
                
        # ARIMA Forecast
        arima_forecast = []
        if state.show_arima:
            analysis = state.cached_analysis.get(coin_id, {})
            arima_forecast = analysis.get("arima", {}).get("forecast", [])
            
        # Consolidar rango vertical para escalar el gráfico correctamente
        all_vals = prices.copy()
        if state.show_ema:
            all_vals.extend([v for v in (ema9 + ema21 + ema55 + ema100) if v is not None])
        if state.show_zscore:
            all_vals.extend([v for v in (sma20 + upper_band + lower_band) if v is not None])
        if state.show_arima and arima_forecast:
            all_vals.extend(arima_forecast)
            
        min_p = min(all_vals)
        max_p = max(all_vals)
        diff = max_p - min_p
        if diff == 0: diff = 1.0
        min_y = min_p - 0.02 * diff
        max_y = max_p + 0.02 * diff
        
        # Color de tendencia alcista/bajista
        is_up = prices[-1] >= prices[0]
        color_primary = COLOR_GREEN if is_up else COLOR_RED
        
        # Crear la serie principal
        series = []
        
        # 1. Banda Z-Score (Bollinger) coloreada como fondo traslúcido
        if state.show_zscore:
            # Dibujar banda superior
            pts_upper = [ft.LineChartDataPoint(i, upper_band[i]) for i in range(n) if upper_band[i] is not None]
            series.append(ft.LineChartData(
                data_points=pts_upper,
                color=ft.colors.with_opacity(0.15, ACCENT_CYAN),
                stroke_width=1,
            ))
            # Dibujar banda inferior
            pts_lower = [ft.LineChartDataPoint(i, lower_band[i]) for i in range(n) if lower_band[i] is not None]
            series.append(ft.LineChartData(
                data_points=pts_lower,
                color=ft.colors.with_opacity(0.15, ACCENT_CYAN),
                stroke_width=1,
            ))
            
        # 2. EMAs
        if state.show_ema:
            series.append(ft.LineChartData(
                data_points=[ft.LineChartDataPoint(i, ema9[i]) for i in range(n) if ema9[i] is not None],
                color="#3B82F6", stroke_width=1.2
            ))
            series.append(ft.LineChartData(
                data_points=[ft.LineChartDataPoint(i, ema21[i]) for i in range(n) if ema21[i] is not None],
                color="#EAB308", stroke_width=1.2
            ))
            series.append(ft.LineChartData(
                data_points=[ft.LineChartDataPoint(i, ema55[i]) for i in range(n) if ema55[i] is not None],
                color="#F97316", stroke_width=1.2
            ))
            
        # 3. Línea del precio principal
        series.append(ft.LineChartData(
            data_points=[ft.LineChartDataPoint(i, prices[i]) for i in range(n)],
            color=color_primary,
            stroke_width=2.5,
            below_line_bgcolor=ft.colors.with_opacity(0.06, color_primary),
        ))
        
        # 4. Proyección ARIMA (Extremo derecho)
        if state.show_arima and arima_forecast:
            arima_pts = [ft.LineChartDataPoint(n - 1, prices[-1])]  # Conectar con el último precio
            for idx, val in enumerate(arima_forecast):
                arima_pts.append(ft.LineChartDataPoint(n + idx, val))
            series.append(ft.LineChartData(
                data_points=arima_pts,
                color="#A855F7",
                stroke_width=2,
                dash_pattern=[5, 5]
            ))
            
        # Generar etiquetas del Eje Y
        y_labels = []
        for i in range(5):
            val = min_y + (i / 4.0) * (max_y - min_y)
            y_labels.append(ft.ChartAxisLabel(
                value=val,
                label=ft.Text(format_price_short(val), color=TEXT_MUTED, size=9, weight=ft.FontWeight.BOLD)
            ))
            
        # Generar etiquetas del Eje X (Mostrar 4 marcas de fecha)
        x_labels = []
        step = max(1, n // 4)
        for i in range(0, n, step):
            timestamp_ms = pts[i][0]
            dt_obj = datetime.fromtimestamp(timestamp_ms / 1000.0)
            fmt = "%H:%M" if state.timeframe in ["1m", "24h"] else "%d/%m"
            x_labels.append(ft.ChartAxisLabel(
                value=i,
                label=ft.Text(dt_obj.strftime(fmt), color=TEXT_MUTED, size=9)
            ))
            
        # Construir el control de LineChart
        chart = ft.LineChart(
            data_series=series,
            border=ft.border.all(1, CARD_BORDER),
            left_axis=ft.ChartAxis(labels=y_labels, labels_size=60),
            bottom_axis=ft.ChartAxis(labels=x_labels, labels_size=20),
            horizontal_grid_lines=ft.ChartGridLines(color="#13213A", width=0.5, dash_pattern=[2, 4]),
            vertical_grid_lines=ft.ChartGridLines(color="#13213A", width=0.5, dash_pattern=[2, 4]),
            min_y=min_y,
            max_y=max_y,
            min_x=0,
            max_x=n + 3 if (state.show_arima and arima_forecast) else n,
            expand=True,
            tooltip_bgcolor=ft.colors.with_opacity(0.9, CARD_BG),
        )
        
        chart_container.content = chart
        page.update()
        
    def format_price_short(val):
        if val >= 1000: return f"${val:,.0f}"
        if val >= 1: return f"${val:,.2f}"
        return f"${val:,.4f}"

    def toggle_indicator(ind):
        if ind == "ema":
            state.show_ema = not state.show_ema
            indicator_ema_btn.bgcolor = ACCENT_BLUE if state.show_ema else "#1E2D4A"
        elif ind == "zscore":
            state.show_zscore = not state.show_zscore
            indicator_zscore_btn.bgcolor = ACCENT_CYAN if state.show_zscore else "#1E2D4A"
        elif ind == "arima":
            state.show_arima = not state.show_arima
            indicator_arima_btn.bgcolor = "#A855F7" if state.show_arima else "#1E2D4A"
        draw_chart()
        
    def change_timeframe(tf):
        state.timeframe = tf
        
        # Actualizar colores de botones
        tf_1m_btn.bgcolor = ACCENT_BLUE if tf == "1m" else "#1E2D4A"
        tf_24h_btn.bgcolor = ACCENT_BLUE if tf == "24h" else "#1E2D4A"
        tf_30d_btn.bgcolor = ACCENT_BLUE if tf == "30d" else "#1E2D4A"
        tf_1y_btn.bgcolor = ACCENT_BLUE if tf == "1y" else "#1E2D4A"
        
        load_chart_data(state.selected_coin)

    # ----------------- Renderizado del Panel Técnico -----------------
    
    def draw_technical_subtab():
        coin_id = state.selected_coin
        results = state.cached_analysis.get(coin_id)
        
        if not results:
            tech_tab_content.content = ft.Container(
                content=ft.ProgressRing(),
                alignment=ft.alignment.center
            )
            page.update()
            return
            
        sub = state.active_tech_subtab
        
        if sub == "consensus":
            # Consenso global
            c = results["consensus"]
            global_verdict = c["global_sig"]
            score = c["global_score"]
            strategy = c["strategy"]
            
            # Mapear colores
            score_color = COLOR_GREEN if score >= 0.4 else (COLOR_RED if score <= -0.4 else TEXT_PRIMARY)
            
            # Gauge simulado (Barra de progreso horizontal centrada)
            # score varía de -2.0 a +2.0. Escalamos a 0.0 - 1.0
            norm_value = (score + 2.0) / 4.0
            
            gauge_bar = ft.ProgressBar(value=norm_value, color=score_color, bgcolor="#13213A", height=10)
            
            card_content = ft.Column(
                controls=[
                    ft.Text(f"Veredicto Unificado: {global_verdict}", size=18, weight=ft.FontWeight.BOLD, color=score_color),
                    ft.Row([
                        ft.Text("Venta Fuerte", size=10, color=TEXT_MUTED),
                        ft.Text(f"Score Cuantitativo: {score:+.2f}", size=12, weight=ft.FontWeight.BOLD, color=score_color),
                        ft.Text("Compra Fuerte", size=10, color=TEXT_MUTED)
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    gauge_bar,
                    ft.Divider(color=CARD_BORDER),
                    ft.Text("Estrategia Cuantitativa Recomendada:", weight=ft.FontWeight.BOLD, size=13, color=TEXT_PRIMARY),
                    ft.Text(strategy, size=12, color=TEXT_PRIMARY),
                    ft.Divider(color=CARD_BORDER),
                    ft.Row([
                        ft.Column([
                            ft.Text("Corto Plazo (24h)", size=11, color=TEXT_MUTED),
                            ft.Text(f"{c['short_sig']} ({c['short_conf']}%)", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ]),
                        ft.Column([
                            ft.Text("Mediano Plazo (48h)", size=11, color=TEXT_MUTED),
                            ft.Text(f"{c['med_sig']} ({c['med_conf']}%)", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ]),
                        ft.Column([
                            ft.Text("Largo Plazo (Macro)", size=11, color=TEXT_MUTED),
                            ft.Text(f"{c['long_sig']} ({c['long_conf']}%)", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ])
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
                ],
                spacing=10
            )
            
        elif sub == "zscore":
            z = results["zscore"]
            score_val = z["z_score"]
            signal = z["signal"]
            color = COLOR_GREEN if signal in ["COMPRA FUERTE", "COMPRA"] else (COLOR_RED if signal in ["VENTA FUERTE", "VENTA"] else TEXT_PRIMARY)
            
            # Z-Score va de -3.0 a +3.0 típicamente. Normalizar para barra: (-3 -> 0.0, +3 -> 1.0)
            norm_z = max(0.0, min(1.0, (score_val + 3.0) / 6.0))
            
            card_content = ft.Column(
                controls=[
                    ft.Text(f"Análisis Estadístico Z-Score: {score_val:+.2f}", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Text(f"Señal de Desviación: {signal}", size=14, weight=ft.FontWeight.BOLD, color=color),
                    ft.Row([
                        ft.Text("Suelo (-3.0)", size=10, color=COLOR_GREEN),
                        ft.Text("Media (0.0)", size=10, color=TEXT_MUTED),
                        ft.Text("Techo (+3.0)", size=10, color=COLOR_RED)
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    ft.ProgressBar(value=norm_z, color=color, bgcolor="#13213A", height=8),
                    ft.Text(z["reason"], size=12, color=TEXT_MUTED),
                    ft.Divider(color=CARD_BORDER),
                    ft.Row([
                        ft.Column([ft.Text("Precio Actual", size=10, color=TEXT_MUTED), ft.Text(format_price_short(z['price']), size=12, color=TEXT_PRIMARY)]),
                        ft.Column([ft.Text("Media 20 Per.", size=10, color=TEXT_MUTED), ft.Text(format_price_short(z['sma']), size=12, color=TEXT_PRIMARY)]),
                        ft.Column([ft.Text("Desv. Estándar", size=10, color=TEXT_MUTED), ft.Text(format_price_short(z['std_dev']), size=12, color=TEXT_PRIMARY)])
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
                ],
                spacing=10
            )
            
        elif sub == "arima":
            a = results["arima"]
            change = a["expected_change"]
            color = COLOR_GREEN if change >= 0 else COLOR_RED
            
            rows = []
            for idx, price in enumerate(a["forecast"]):
                rows.append(ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(f"T + {idx+1}")),
                        ft.DataCell(ft.Text(format_price_short(price), weight=ft.FontWeight.BOLD))
                    ]
                ))
                
            card_content = ft.Column(
                controls=[
                    ft.Text("Modelo de Series Temporales ARIMA(3,1,0)", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Text(f"Cambio Acumulado Esperado: {change:+.3f}%", size=14, weight=ft.FontWeight.BOLD, color=color),
                    ft.Text(a["reason"], size=11, color=TEXT_MUTED),
                    ft.Divider(color=CARD_BORDER),
                    ft.Text("Proyección del Precio (Próximos 3 Intervalos):", size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.DataTable(
                        columns=[
                            ft.DataColumn(ft.Text("Intervalo")),
                            ft.DataColumn(ft.Text("Precio Proyectado"))
                        ],
                        rows=rows,
                        heading_row_height=30,
                        data_row_min_height=30
                    )
                ],
                spacing=10
            )
            
        elif sub == "ml":
            m = results["ml_tree"]
            change = m["expected_change"]
            color = COLOR_GREEN if change >= 0 else COLOR_RED
            
            # Importancia de variables: [RSI, MACD, EMA Gap, Momentum]
            feats = ["RSI (14)", "MACD Hist", "EMA Gap %", "Momentum (3)"]
            imp_bars = []
            for idx, importance in enumerate(m["importance"]):
                imp_bars.append(ft.Column([
                    ft.Row([
                        ft.Text(feats[idx], size=11, color=TEXT_PRIMARY),
                        ft.Text(f"{importance*100:.1f}%", size=11, color=TEXT_MUTED)
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    ft.ProgressBar(value=importance, color=ACCENT_CYAN, bgcolor="#13213A", height=6)
                ]))
                
            card_content = ft.Column(
                controls=[
                    ft.Text("Machine Learning: Random Forest Regressor", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Text(f"Retorno Esperado (3 pasos): {change:+.3f}%", size=14, weight=ft.FontWeight.BOLD, color=color),
                    ft.Text(m["reason"], size=11, color=TEXT_MUTED),
                    ft.Divider(color=CARD_BORDER),
                    ft.Text("Importancia de Variables en la Predicción:", size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Column(controls=imp_bars, spacing=8)
                ],
                spacing=10
            )
            
        elif sub == "funding":
            f = results["funding"]
            rate = f["funding_rate"]
            color = COLOR_GREEN if rate >= 0.0001 else (COLOR_RED if rate < 0 else TEXT_PRIMARY)
            
            card_content = ft.Column(
                controls=[
                    ft.Text("Tasas de Financiación de Futuros Perpetuos", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Text(f"Tasa de Financiación: {rate*100.0:.4f}%", size=14, weight=ft.FontWeight.BOLD, color=color),
                    ft.Text(f"Oportunidad detectada: {f['signal']}", size=13, weight=ft.FontWeight.BOLD, color=color),
                    ft.Text(f["reason"], size=11, color=TEXT_MUTED),
                    ft.Divider(color=CARD_BORDER),
                    ft.Row([
                        ft.Column([ft.Text("APY Nominal", size=10, color=TEXT_MUTED), ft.Text(f"{f['apy_nominal']:.2f}%", size=12, color=TEXT_PRIMARY, weight=ft.FontWeight.BOLD)]),
                        ft.Column([ft.Text("APY Compuesto", size=10, color=TEXT_MUTED), ft.Text(f"{f['apy_compound']:.2f}%", size=12, color=TEXT_PRIMARY, weight=ft.FontWeight.BOLD)]),
                        ft.Column([ft.Text("Precio Índice", size=10, color=TEXT_MUTED), ft.Text(format_price_short(f['index_price']), size=12, color=TEXT_PRIMARY)])
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
                ],
                spacing=10
            )
            
        tech_tab_content.content = ft.Container(
            content=card_content,
            bgcolor=CARD_BG,
            border=ft.border.all(1, CARD_BORDER),
            border_radius=10,
            padding=15
        )
        page.update()

    def on_main_tab_change(idx):
        if idx == 0:
            state.active_tab = "chart"
            chart_view.content = chart_view_content
            technical_view.content = None
            draw_chart()
        else:
            state.active_tab = "technical"
            chart_view.content = None
            technical_view.content = technical_view_content
            draw_technical_subtab()
        page.update()

    # ----------------- Renderizado del Sidebar (Cards) -----------------
    
    def draw_sidebar_cards():
        sidebar_cards_container.controls.clear()
        
        for coin_id, cfg in COINS_CONFIG.items():
            name = cfg["name"]
            symbol = cfg["symbol"]
            
            # Obtener datos de precio en caché
            price_data = state.prices_data.get(coin_id, {"price": 0.0, "change": 0.0})
            price = price_data["price"]
            change = price_data["change"]
            
            price_str = f"${price:,.2f}" if price >= 1.0 else f"${price:,.5f}"
            change_str = f"{change:+.2f}%"
            change_color = COLOR_GREEN if change >= 0 else COLOR_RED
            
            # Estilo de tarjeta activa
            is_active = (state.selected_coin == coin_id)
            border_color = ACCENT_BLUE if is_active else CARD_BORDER
            bg = "#13213A" if is_active else CARD_BG
            
            # Crear tarjeta como contenedor táctil interactivo
            card = ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Column(
                            controls=[
                                ft.Text(name, size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                ft.Text(symbol, size=11, color=TEXT_MUTED)
                            ],
                            alignment=ft.MainAxisAlignment.CENTER,
                            spacing=2,
                            expand=True
                        ),
                        ft.Column(
                            controls=[
                                ft.Text(price_str, size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                ft.Text(change_str, size=12, weight=ft.FontWeight.BOLD, color=change_color)
                            ],
                            alignment=ft.MainAxisAlignment.CENTER,
                            horizontal_alignment=ft.CrossAxisAlignment.END,
                            spacing=2
                        )
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN
                ),
                bgcolor=bg,
                border=ft.border.all(1.2, border_color),
                border_radius=8,
                padding=ft.padding.symmetric(horizontal=12, vertical=10),
                height=65,
                on_click=lambda _, cid=coin_id: select_coin(cid),
            )
            sidebar_cards_container.controls.append(card)
        page.update()

    # ----------------- Modal: Configuración de Alertas -----------------
    
    def show_alerts_modal():
        # Cargar valores actuales
        cfg = load_alerts_config()
        
        chk_sound = ft.Checkbox(label="Habilitar sonido del sistema (PC)", value=cfg.get("sound_enabled", True))
        
        chk_email = ft.Checkbox(label="Enviar alertas por Email", value=cfg.get("email_enabled", False))
        txt_sender = ft.TextField(label="Remitente Gmail", value=cfg.get("email_sender", ""), text_size=12)
        txt_password = ft.TextField(label="Contraseña de Aplicación Gmail", value=cfg.get("email_password", ""), password=True, can_reveal_password=True, text_size=12)
        txt_recipient = ft.TextField(label="Destinatario Gmail (Opcional)", value=cfg.get("email_recipient", ""), text_size=12)
        
        chk_whatsapp = ft.Checkbox(label="Enviar alertas por WhatsApp (CallMeBot)", value=cfg.get("whatsapp_enabled", False))
        txt_phone = ft.TextField(label="Número Celular (+54...)", value=cfg.get("whatsapp_phone", ""), text_size=12)
        txt_apikey = ft.TextField(label="Apikey CallMeBot", value=cfg.get("whatsapp_apikey", ""), text_size=12)
        
        chk_telegram = ft.Checkbox(label="Enviar alertas por Telegram", value=cfg.get("telegram_enabled", False))
        txt_token = ft.TextField(label="Bot Token de Telegram", value=cfg.get("telegram_token", ""), text_size=12)
        txt_chat_id = ft.TextField(label="Chat ID de Telegram", value=cfg.get("telegram_chat_id", ""), text_size=12)
        
        def save_alerts(e):
            new_cfg = {
                "sound_enabled": chk_sound.value,
                "email_enabled": chk_email.value,
                "email_sender": txt_sender.value.strip(),
                "email_password": txt_password.value.strip(),
                "email_recipient": txt_recipient.value.strip(),
                "whatsapp_enabled": chk_whatsapp.value,
                "whatsapp_phone": txt_phone.value.strip(),
                "whatsapp_apikey": txt_apikey.value.strip(),
                "telegram_enabled": chk_telegram.value,
                "telegram_token": txt_token.value.strip(),
                "telegram_chat_id": txt_chat_id.value.strip()
            }
            save_alerts_config(new_cfg)
            global ALERTS_CONFIG
            ALERTS_CONFIG.update(new_cfg)
            alerts_dialog.open = False
            page.update()
            
        alerts_dialog = ft.AlertDialog(
            title=ft.Text("🔔 Configurar Notificaciones", weight=ft.FontWeight.BOLD),
            content=ft.Container(
                content=ft.Column([
                    chk_sound,
                    ft.Divider(height=1),
                    chk_email,
                    txt_sender, txt_password, txt_recipient,
                    ft.Divider(height=1),
                    chk_whatsapp,
                    txt_phone, txt_apikey,
                    ft.Divider(height=1),
                    chk_telegram,
                    txt_token, txt_chat_id
                ], scroll=ft.ScrollMode.AUTO, spacing=10),
                width=450,
                height=450
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: close_dialog(alerts_dialog)),
                ft.ElevatedButton("Guardar", bgcolor=ACCENT_BLUE, color="white", on_click=save_alerts)
            ],
            actions_alignment=ft.MainAxisAlignment.END
        )
        
        page.dialog = alerts_dialog
        alerts_dialog.open = True
        page.update()

    # ----------------- Modal: Gestión de Criptomonedas -----------------
    
    def show_manage_coins_modal():
        coins_list_col = ft.Column(spacing=5, scroll=ft.ScrollMode.AUTO)
        
        def refresh_coins_list():
            coins_list_col.controls.clear()
            for cid, info in COINS_CONFIG.items():
                coins_list_col.controls.append(
                    ft.Row([
                        ft.Text(f"{info['name']} ({info['symbol']})", size=13, weight=ft.FontWeight.BOLD, expand=True),
                        ft.IconButton(ft.icons.DELETE, icon_color=COLOR_RED, on_click=lambda _, coin_id=cid: delete_coin(coin_id))
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
                )
            page.update()
            
        def delete_coin(coin_id):
            if coin_id in COINS_CONFIG:
                if len(COINS_CONFIG) <= 1:
                    show_snackbar("Debe quedar al menos 1 criptomoneda activa.")
                    return
                COINS_CONFIG.pop(coin_id)
                save_coins_config(COINS_CONFIG)
                if state.selected_coin == coin_id:
                    state.selected_coin = list(COINS_CONFIG.keys())[0]
                refresh_coins_list()
                draw_sidebar_cards()
                select_coin(state.selected_coin)
                
        # Agregar moneda
        txt_coin_id = ft.TextField(label="ID CoinGecko (ej: solana)", text_size=12)
        txt_symbol = ft.TextField(label="Símbolo Ticker (ej: SOL)", text_size=12)
        txt_name = ft.TextField(label="Nombre en pantalla (ej: Solana)", text_size=12)
        
        def add_coin(e):
            cid = txt_coin_id.value.strip().lower()
            sym = txt_symbol.value.strip().upper()
            name = txt_name.value.strip()
            
            if not cid or not sym or not name:
                show_snackbar("Todos los campos son obligatorios.")
                return
                
            if cid in COINS_CONFIG:
                show_snackbar("La moneda ya está en la lista.")
                return
                
            COINS_CONFIG[cid] = {"symbol": sym, "name": name}
            save_coins_config(COINS_CONFIG)
            
            # Inicializar cachés
            state.realtime_history[cid] = []
            state.cached_analysis[cid] = {}
            
            txt_coin_id.value = ""
            txt_symbol.value = ""
            txt_name.value = ""
            
            refresh_coins_list()
            draw_sidebar_cards()
            trigger_update()
            show_snackbar(f"{name} agregado con éxito.")
            
        refresh_coins_list()
        
        manage_dialog = ft.AlertDialog(
            title=ft.Text("🪙 Gestionar Monedas", weight=ft.FontWeight.BOLD),
            content=ft.Container(
                content=ft.Column([
                    ft.Text("Monedas Activas:", weight=ft.FontWeight.BOLD, size=12),
                    ft.Container(content=coins_list_col, height=180, border=ft.border.all(1, CARD_BORDER), padding=5, border_radius=5),
                    ft.Divider(height=1),
                    ft.Text("Agregar Nueva Criptomoneda:", weight=ft.FontWeight.BOLD, size=12),
                    txt_coin_id,
                    txt_symbol,
                    txt_name,
                    ft.ElevatedButton("Agregar Activo", icon=ft.icons.ADD, bgcolor=ACCENT_CYAN, color="white", on_click=add_coin)
                ], scroll=ft.ScrollMode.AUTO, spacing=10),
                width=420,
                height=520
            ),
            actions=[
                ft.TextButton("Cerrar", on_click=lambda _: close_dialog(manage_dialog))
            ]
        )
        
        page.dialog = manage_dialog
        manage_dialog.open = True
        page.update()

    def close_dialog(dlg):
        dlg.open = False
        page.update()
        
    def show_snackbar(msg):
        page.snack_bar = ft.SnackBar(content=ft.Text(msg))
        page.snack_bar.open = True
        page.update()

    # ----------------- Hilo de Control y Temporizador -----------------
    
    def timer_tick():
        while True:
            time.sleep(1)
            state.time_left -= 1
            
            if state.time_left <= 0:
                state.time_left = 60
                trigger_update()
                
            # Actualizar progreso del temporizador de manera segura
            try:
                timer_progress.value = state.time_left / 60.0
                page.update()
            except Exception:
                # La aplicación se cerró
                break
                
    # Inicializar pantalla
    chart_view.content = chart_view_content
    technical_view.content = None
    
    adjust_layout()
    trigger_update()
    select_coin(state.selected_coin)
    
    # Lanzar hilo del temporizador
    threading.Thread(target=timer_tick, daemon=True).start()

# Lanzar Flet
if __name__ == "__main__":
    # Arranca Flet en modo Desktop nativo por defecto
    ft.app(target=main)
