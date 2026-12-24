import streamlit as st
import requests
import pandas as pd
import numpy as np
import gzip
import json
import time
from datetime import datetime, timedelta
import pytz

st.set_page_config(page_title="Ultra-Fast Nifty & Sensex Live Scanner", layout="wide")
# ==============================================================================
# AUTO-BOX & DASHBOARD CARD STYLING (Paste right after st.set_page_config)
# ==============================================================================
st.markdown("""
<style>
    /* 1. Har metric (Spot, RSI, ADX, Range) ko ek saaf card/box mein badalna */
    div[data-testid="stMetric"] {
        background-color: rgba(255, 255, 255, 0.05); !important;
        
        
        border: 1px solid #30363d;
        padding: 12px 15px;
        border-radius: 10px;
        box-shadow: 0 2px 6px rgba(0, 0, 0, 0.3);
    }
    div[data-testid="stMetricLabel"] {
        font-size: 13px !important;
        color: #8b949e !important;
        font-weight: 600 !important;
    }
    div[data-testid="stMetricValue"] {
        font-size: 22px !important;
        font-weight: 700 !important;
    }

    /* 2. Har Alert / Status line (Neutral, Scalp, VIX Alert) ko chamakdar box banana */
    div[data-testid="stAlert"] {
        border-radius: 10px !important;
        border-left-width: 6px !important;
        padding: 12px 16px !important;
        font-weight: 600 !important;
        box-shadow: 0 3px 8px rgba(0, 0, 0, 0.25);
        margin-top: 8px !important;
        margin-bottom: 8px !important;
    }

    /* 3. Story/Text lines (Key Levels, Trend, Option Chain) ko alag-alag box mein pack karna */
    div[data-testid="stMarkdownContainer"] p {
        background-color: rgba(255, 255, 255, 0.03); !important;
        
        
        border: 1px solid #262c3a;
        border-left: 4px solid #3b82f6;
        padding: 8px 12px;
        border-radius: 6px;
        margin-bottom: 6px !important;
        font-size: 14px;
    }
</style>
""", unsafe_allow_html=True)
# ==============================================================================

IST = pytz.timezone('Asia/Kolkata')
UPSTOX_API = "https://api.upstox.com/v2"
UPSTOX_ASSETS = "https://assets.upstox.com/market-quote/instruments/exchange"
AUDIO_SRC = "https://actions.google.com/sounds/v1/alarms/beep_short.ogg"

@st.cache_resource
def get_http_session():
    return requests.Session()

SESSION = get_http_session()

def get_next_expiry(weekday):
    today = datetime.now(IST).date()
    days_ahead = (weekday - today.weekday() + 7) % 7
    if days_ahead == 0:
        return today
    return today + timedelta(days=days_ahead)

@st.cache_data(ttl=14400)
def fetch_upstox_instruments():
    nifty_exp = get_next_expiry(1)   # Nifty = Tuesday
    sensex_exp = get_next_expiry(3)  # Sensex = Thursday
    defaults = {
        "NIFTY": {"fut_key": "NSE_FO|43210", "expiry": nifty_exp.strftime("%Y-%m-%d")},
        "SENSEX": {"fut_key": "BSE_FO|83210", "expiry": sensex_exp.strftime("%Y-%m-%d")}
    }
    try:
        nse_data = json.loads(gzip.decompress(SESSION.get(f"{UPSTOX_ASSETS}/NSE.json.gz", timeout=10).content))
        bse_data = json.loads(gzip.decompress(SESSION.get(f"{UPSTOX_ASSETS}/BSE.json.gz", timeout=10).content))
        today_ms = int(datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)

        nifty_futs = [x for x in nse_data if x.get('name') == 'NIFTY' and x.get('instrument_type') == 'FUT' and x.get('expiry', 0) >= today_ms]
        nifty_opts = [x for x in nse_data if x.get('name') == 'NIFTY' and x.get('instrument_type') in ['CE', 'PE'] and x.get('expiry', 0) >= today_ms]
        if nifty_futs:
            defaults["NIFTY"]["fut_key"] = sorted(nifty_futs, key=lambda x: x['expiry'])[0]['instrument_key']
        if nifty_opts:
            nearest_exp_ms = sorted(nifty_opts, key=lambda x: x['expiry'])[0]['expiry']
            defaults["NIFTY"]["expiry"] = datetime.fromtimestamp(nearest_exp_ms / 1000, tz=IST).strftime("%Y-%m-%d")

        sensex_futs = [x for x in bse_data if x.get('name') == 'SENSEX' and x.get('instrument_type') == 'FUT' and x.get('expiry', 0) >= today_ms]
        sensex_opts = [x for x in bse_data if x.get('name') == 'SENSEX' and x.get('instrument_type') in ['CE', 'PE'] and x.get('expiry', 0) >= today_ms]
        if sensex_futs:
            defaults["SENSEX"]["fut_key"] = sorted(sensex_futs, key=lambda x: x['expiry'])[0]['instrument_key']
        if sensex_opts:
            nearest_sexp_ms = sorted(sensex_opts, key=lambda x: x['expiry'])[0]['expiry']
            defaults["SENSEX"]["expiry"] = datetime.fromtimestamp(nearest_sexp_ms / 1000, tz=IST).strftime("%Y-%m-%d")
    except Exception:
        pass
    return defaults

auto_keys = fetch_upstox_instruments()
for key_name, default_val in [
    ('oi_history', {}),
    ('straddle_history', {}),
    ('signal_logs', [])
]:
    if key_name not in st.session_state:
        st.session_state[key_name] = default_val

with st.sidebar:
    st.header("⚡ अल्ट्रा-फास्ट स्कैनर सेटिंग्स")
    access_token = st.text_input("🔑 Upstox Access Token डालें", type="password")
    
    test_mode = st.toggle("🧪 ऑफ-मार्केट टेस्टिंग मोड (रविवार/छुट्टी)", value=False, help="पिछले कारोबारी दिन के कैंडल डेटा पर सिग्नल टेस्ट करें")
    test_candle_limit = 75
    if test_mode:
        test_candle_limit = st.slider("⏪ पिछले दिन की कैंडल स्लाइडर (12 = 10:15 AM, 75 = 3:30 PM)", min_value=12, max_value=75, value=45)
        auto_refresh = False
    else:
        auto_refresh = st.toggle("🔄 लाइव ऑटो-रिफ्रेश चालू रखें", value=True)
        
    refresh_sec = st.slider("⏱️ रिफ्रेश स्पीड (सेकंड में)", min_value=1, max_value=15, value=2, help="1 या 2 सेकंड सबसे तेज़ लाइव अपडेट के लिए")
    sound_alert = st.toggle("🔔 ब्रेकआउट साउंड अलर्ट", value=True)
    if st.button("🔄 Manual Refresh (तुरंत डेटा लाएं)", use_container_width=True):
        st.rerun()          
    with st.expander("🛠️ एडवांस / Expiry सेटिंग्स"):
        nifty_fut = st.text_input("Nifty Futures Key", value=auto_keys["NIFTY"]["fut_key"])
        nifty_exp = st.text_input("Nifty Expiry (YYYY-MM-DD)", value=auto_keys["NIFTY"]["expiry"])
        sensex_fut = st.text_input("Sensex Futures Key", value=auto_keys["SENSEX"]["fut_key"])
        sensex_exp = st.text_input("Sensex Expiry (YYYY-MM-DD)", value=auto_keys["SENSEX"]["expiry"])

CONFIG = {
    "NIFTY": {"spot_key": "NSE_INDEX|Nifty 50", "fut_key": nifty_fut, "expiry": nifty_exp, "strike_step": 50, "max_range": 55, "gamma_threshold": 0.0020},
    "SENSEX": {"spot_key": "BSE_INDEX|SENSEX", "fut_key": sensex_fut, "expiry": sensex_exp, "strike_step": 100, "max_range": 160, "gamma_threshold": 0.0008}
}

HEADERS = {'Accept': 'application/json', 'Authorization': f'Bearer {access_token.strip()}'}

SECTOR_KEYS = {
    "India VIX": "NSE_INDEX|India VIX",
    "Bank Nifty": "NSE_INDEX|Nifty Bank",
    "Nifty IT": "NSE_INDEX|Nifty IT",
    "FinNifty": "NSE_INDEX|Nifty Fin Service"
}

HEAVYWEIGHTS = ["NSE_EQ|INE040A01034", "NSE_EQ|INE002A01018", "NSE_EQ|INE090A01021", "NSE_EQ|INE009A01021"]

NIFTY_50_KEYS = list(set([
    "NSE_EQ|INE423A01024", "NSE_EQ|INE742F01042", "NSE_EQ|INE021A01026", "NSE_EQ|INE238A01034",
    "NSE_EQ|INE917I01010", "NSE_EQ|INE296A01024", "NSE_EQ|INE918I01026", "NSE_EQ|INE028A01039",
    "NSE_EQ|INE002A01018", "NSE_EQ|INE397D01024", "NSE_EQ|INE216A01030", "NSE_EQ|INE059A01026",
    "NSE_EQ|INE522F01014", "NSE_EQ|INE089A01023", "NSE_EQ|INE155A01022", "NSE_EQ|INE066A01021",
    "NSE_EQ|INE123W01016", "NSE_EQ|INE860A01027", "NSE_EQ|INE040A01034", "NSE_EQ|INE795G01014",
    "NSE_EQ|INE038A01020", "NSE_EQ|INE030A01027", "NSE_EQ|INE090A01021", "NSE_EQ|INE095A01012",
    "NSE_EQ|INE009A01021", "NSE_EQ|INE154A01025", "NSE_EQ|INE019A01038", "NSE_EQ|INE237A01028",
    "NSE_EQ|INE018A01030", "NSE_EQ|INE101A01026", "NSE_EQ|INE585B01010", "NSE_EQ|INE239A01024",
    "NSE_EQ|INE733E01010", "NSE_EQ|INE769A01020", "NSE_EQ|INE752E01010", "NSE_EQ|INE192R01011",
    "NSE_EQ|INE467B01029", "NSE_EQ|INE062A01020", "NSE_EQ|INE044A01036", "NSE_EQ|INE669C01036",
    "NSE_EQ|INE280A01028", "NSE_EQ|INE192A01025", "NSE_EQ|INE081A01020", "NSE_EQ|INE685A01028",
    "NSE_EQ|INE481G01011", "NSE_EQ|INE628A01036", "NSE_EQ|INE075A01022"
]))
def play_beep():
    st.components.v1.html(f'<audio autoplay><source src="{AUDIO_SRC}" type="audio/ogg"></audio>', height=0)

def smart_money(price, prev_price, oi, prev_oi):
    if prev_oi == 0 or oi == 0:
        return "⚪ OI डेटा नहीं"
    if price > prev_price and oi > prev_oi:
        return "🟢 Smart IN (Long Buildup)"
    elif price < prev_price and oi > prev_oi:
        return "🔴 Smart OUT (Short Buildup)"
    elif price > prev_price and oi < prev_oi:
        return "🟡 Covering (Short Covering)"
    else:
        return "⚪ Bhag rahe (Long Unwinding)"

def volume_signal(volume, avg_volume):
    if avg_volume > 0 and volume >= 2 * avg_volume:
        return "🔥 Vol 2x"
    return ""

def calculate_supertrend(df, period=7, multiplier=3.0):
    hl2 = (df['high'] + df['low']) / 2
    tr = pd.concat([
        df['high'] - df['low'],
        np.abs(df['high'] - df['close'].shift()),
        np.abs(df['low'] - df['close'].shift())
    ], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    upperband = hl2 + (multiplier * atr)
    lowerband = hl2 - (multiplier * atr)
    
    in_uptrend = [True] * len(df)
    for i in range(1, len(df)):
        if df['close'].iloc[i] > upperband.iloc[i - 1]:
            in_uptrend[i] = True
        elif df['close'].iloc[i] < lowerband.iloc[i - 1]:
            in_uptrend[i] = False
        else:
            in_uptrend[i] = in_uptrend[i - 1]
            if in_uptrend[i] and lowerband.iloc[i] < lowerband.iloc[i - 1]:
                lowerband.iloc[i] = lowerband.iloc[i - 1]
            if not in_uptrend[i] and upperband.iloc[i] > upperband.iloc[i - 1]:
                upperband.iloc[i] = upperband.iloc[i - 1]
    return pd.Series(in_uptrend, index=df.index)

def calculate_max_pain(oc_list):
    strikes = [item['strike_price'] for item in oc_list]
    if not strikes:
        return 0
    min_pain = float('inf')
    max_pain_strike = 0
    for exp_strike in strikes:
        total_loss = 0
        for item in oc_list:
            k = item['strike_price']
            c_oi = item.get('call_options', {}).get('market_data', {}).get('oi', 0)
            p_oi = item.get('put_options', {}).get('market_data', {}).get('oi', 0)
            if exp_strike > k:
                total_loss += (exp_strike - k) * c_oi
            elif exp_strike < k:
                total_loss += (k - exp_strike) * p_oi
        if total_loss < min_pain:
            min_pain = total_loss
            max_pain_strike = exp_strike
    return max_pain_strike

@st.cache_data(ttl=3600)
def get_previous_day_hl(instrument_key, token, ref_date_str=None):
    encoded_key = requests.utils.quote(instrument_key, safe='')
    to_date = datetime.now(IST).strftime("%Y-%m-%d")
    from_date = (datetime.now(IST) - timedelta(days=10)).strftime("%Y-%m-%d")
    url = f"{UPSTOX_API}/historical-candle/{encoded_key}/day/{to_date}/{from_date}"
    headers = {'Accept': 'application/json', 'Authorization': f'Bearer {token.strip()}'}
    try:
        res = SESSION.get(url, headers=headers, timeout=5).json()
        if res.get('status') == 'success' and res.get('data', {}).get('candles'):
            target_skip = ref_date_str if ref_date_str else datetime.now(IST).strftime("%Y-%m-%d")
            for c in res['data']['candles']:
                if not c[0].startswith(target_skip):
                    return round(c[2], 2), round(c[3], 2)
    except Exception:
        pass
    return None, None

@st.cache_data(ttl=14400)
def _fetch_1m_candles_raw(instrument_key, token):
    encoded_key = requests.utils.quote(instrument_key, safe='')
    to_date = datetime.now(IST).strftime("%Y-%m-%d")
    from_date = (datetime.now(IST) - timedelta(days=5)).strftime("%Y-%m-%d")
    hist_url = f"{UPSTOX_API}/historical-candle/{encoded_key}/1minute/{to_date}/{from_date}"
    headers = {'Accept': 'application/json', 'Authorization': f'Bearer {token.strip()}'}
    raw = SESSION.get(hist_url, headers=headers, timeout=8)
    if not raw.text or not raw.text.strip():
        return [], f"HTTP {raw.status_code}: खाली जवाब"
    h_res = raw.json()
    if h_res.get('status') == 'success' and h_res.get('data', {}).get('candles'):
        return h_res['data']['candles'], None
    err = h_res.get('errors', [{}])[0].get('message', str(h_res))
    return [], f"HTTP {raw.status_code}: {err}"

def get_cached_past_1m_candles(instrument_key, token):
    try:
        candles, err = _fetch_1m_candles_raw(instrument_key, token)
        if not candles:
            _fetch_1m_candles_raw.clear()
            st.sidebar.error(f"🔍 Candle API ({instrument_key.split('|')[-1]}): {err}")
        return candles
    except Exception as e:
        _fetch_1m_candles_raw.clear()
        st.sidebar.error(f"🔍 Candle Exception: {e}")
        return []
        

def get_market_and_sectors_data(is_test_mode=False):
    all_keys = NIFTY_50_KEYS + list(SECTOR_KEYS.values())
    url = f"{UPSTOX_API}/market-quote/quotes"
    try:
        res = SESSION.get(url, headers=HEADERS, params={'instrument_key': ",".join(all_keys)}, timeout=4).json()
    except Exception as e:
        return pd.DataFrame(), 0, 0, 0, {}, f"API कनेक्शन एरर: {e}"
    
    stocks_list, sectors_data = [], {}
    adv, dec, hw_green = 0, 0, 0
    if res.get('status') == 'success':
        data_dict = res.get('data', {})
        for sec_name, sec_key in SECTOR_KEYS.items():
            info = data_dict.get(sec_key) or data_dict.get(sec_key.replace('|', ':'))
            if info:
                ltp, net_chg = info.get('last_price', 0), info.get('net_change', 0)
                prev_close = ltp - net_chg
                pct = round((net_chg / prev_close) * 100, 2) if prev_close > 0 else 0
                sectors_data[sec_name] = {"ltp": round(ltp, 2), "pct": pct}
        for key, info in data_dict.items():
            inst_token = info.get('instrument_token', '')
            if inst_token not in NIFTY_50_KEYS:
                continue
            symbol = info.get('symbol', key.split('|')[-1])
            ltp, net_chg = info.get('last_price', 0), info.get('net_change', 0)
            prev_close = ltp - net_chg
            pct_chg = round((net_chg / prev_close) * 100, 2) if prev_close > 0 else 0
            if net_chg > 0:
                adv += 1
                if inst_token in HEAVYWEIGHTS:
                    hw_green += 1
            elif net_chg < 0:
                dec += 1
            stocks_list.append({"Stock": symbol, "LTP": ltp, "Change %": pct_chg})
        
        if is_test_mode and adv == 0 and dec == 0:
            adv, dec, hw_green = 32, 18, 3

        df_stocks = pd.DataFrame(stocks_list)
        if not df_stocks.empty:
            df_stocks = df_stocks.sort_values(by="Change %", ascending=False).reset_index(drop=True)
        return df_stocks, adv, dec, hw_green, sectors_data, None
    else:
        err_msg = res.get('errors', [{}])[0].get('message', 'टोकन अमान्य या एक्सपायर हो गया है')
        return pd.DataFrame(), 0, 0, 0, {}, err_msg
def get_live_ltp(instrument_key):
    try:
        res = SESSION.get(f"{UPSTOX_API}/market-quote/ltp", headers=HEADERS, params={'instrument_key': instrument_key}, timeout=2).json()
        if res.get('status') == 'success':
            data = res.get('data', {})
            info = data.get(instrument_key) or data.get(instrument_key.replace('|', ':'))
            if info:
                return info.get('last_price')
    except Exception:
        pass
    return None

def get_5m_candles(instrument_key, token, is_futures=False, is_test_mode=False, test_limit=75):
    encoded_key = requests.utils.quote(instrument_key, safe='')
    intra_url = f"{UPSTOX_API}/historical-candle/intraday/{encoded_key}/1minute"
    
    candles = list(get_cached_past_1m_candles(instrument_key, token))
    live_ltp = None
    if not is_test_mode:
        try:
            i_res = SESSION.get(intra_url, headers=HEADERS, timeout=3).json()
            if i_res.get('status') == 'success' and i_res.get('data', {}).get('candles'):
                candles.extend(i_res['data']['candles'])
        except Exception:
            pass
        live_ltp = get_live_ltp(instrument_key)

    if not candles:
        return pd.DataFrame(), pd.DataFrame(), None

    df = pd.DataFrame(candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume', 'oi'])
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df = df.drop_duplicates(subset=['timestamp']).sort_values('timestamp').reset_index(drop=True).set_index('timestamp')
    
    # अब 5min की जगह सीधे 1-मिनट कैंडल इस्तेमाल होगी (तेज़ सिग्नल के लिए)
    df_1m = df.copy()
    if df_1m.empty:
        return df_1m, pd.DataFrame(), None

    active_date = df_1m.index[-1].date() if is_test_mode else datetime.now(IST).date()

    if is_test_mode:
        past_days = df_1m[df_1m.index.date < active_date]
        # टेस्ट मोड के 5m स्लाइडर (12-75) को 1m कैंडल्स (x5) में बदला गया
        last_day_df = df_1m[df_1m.index.date == active_date].iloc[:test_limit * 5]
        df_1m = pd.concat([past_days, last_day_df])
    elif live_ltp is not None and len(df_1m) > 0:
        # चालू 1-मिनट कैंडल में हर सेकंड का Live LTP इंजेक्ट करें
        df_1m.iloc[-1, df_1m.columns.get_loc('close')] = live_ltp
        df_1m.iloc[-1, df_1m.columns.get_loc('high')] = max(df_1m.iloc[-1]['high'], live_ltp)
        df_1m.iloc[-1, df_1m.columns.get_loc('low')] = min(df_1m.iloc[-1]['low'], live_ltp)

    if is_futures:
        is_active_day = (df_1m.index.date == active_date)
        tp = (df_1m['high'] + df_1m['low'] + df_1m['close']) / 3
        day_tp_vol = (tp * df_1m['volume']).where(is_active_day, 0)
        day_vol = df_1m['volume'].where(is_active_day, 0)
        cum_vol = day_vol.cumsum()
        df_1m['VWAP'] = np.where(cum_vol > 0, day_tp_vol.cumsum() / cum_vol, df_1m['close'])

    delta = df_1m['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    df_1m['RSI'] = 100 - (100 / (1 + (gain / loss)))
    df_1m['EMA9'] = df_1m['close'].ewm(span=9, adjust=False).mean()
    df_1m['EMA20'] = df_1m['close'].ewm(span=20, adjust=False).mean()
    df_1m['ST_UP'] = calculate_supertrend(df_1m, period=7, multiplier=3.0)

    tr = pd.concat([df_1m['high'] - df_1m['low'], np.abs(df_1m['high'] - df_1m['close'].shift()), np.abs(df_1m['low'] - df_1m['close'].shift())], axis=1).max(axis=1)
    up_move, down_move = df_1m['high'] - df_1m['high'].shift(), df_1m['low'].shift() - df_1m['low']
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    tr_smooth = tr.rolling(window=14).sum()
    plus_di = 100 * (pd.Series(plus_dm, index=df_1m.index).rolling(window=14).sum() / tr_smooth)
    minus_di = 100 * (pd.Series(minus_dm, index=df_1m.index).rolling(window=14).sum() / tr_smooth)
    df_1m['ADX'] = ((np.abs(plus_di - minus_di) / (plus_di + minus_di)) * 100).rolling(window=14).mean()

    # बड़े टाइमफ्रेम (15m - बड़े बाबा) बैकग्राउंड में दिशा तय करने के लिए
    df_15m = df_1m[['open', 'high', 'low', 'close', 'volume']].resample('15min').agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'volume': 'sum'}).dropna()
    if len(df_15m) >= 5:
        df_15m['EMA9'] = df_15m['close'].ewm(span=9, adjust=False).mean()
        df_15m['EMA20'] = df_15m['close'].ewm(span=20, adjust=False).mean()

    return df_1m, df_15m, active_date
def analyze_index(name, cfg, adv, dec, hw_green, token, is_test_mode=False, test_limit=75):
    spot_df, spot_15m, active_date = get_5m_candles(cfg['spot_key'], token, is_futures=False, is_test_mode=is_test_mode, test_limit=test_limit)
    fut_df, _, _ = get_5m_candles(cfg['fut_key'], token, is_futures=True, is_test_mode=is_test_mode, test_limit=test_limit)
    
    ref_date_str = active_date.strftime("%Y-%m-%d") if active_date else None
    pdh, pdl = get_previous_day_hl(cfg['spot_key'], token, ref_date_str)
    
    if len(spot_df) < 35 or len(fut_df) < 35:
        return {"status": "waiting", "msg": "कैंडल डेटा लोड हो रहा है (या मार्केट बंद है — कृपया टेस्टिंग मोड चालू करें)..."}

    # लाइव मोड में चालू कैंडल (iloc[-1]) में Live LTP इंजेक्ट है, इसलिए इंडिकेटर्स भी लाइव रिएक्ट करेंगे
    active_candle = spot_df.iloc[-1] if not is_test_mode else spot_df.iloc[-2]
    closed_candle, prev_candle = spot_df.iloc[-2], spot_df.iloc[-3]
    closed_fut, prev_fut = fut_df.iloc[-2], fut_df.iloc[-3]
    sim_time_str = active_candle.name.strftime("%d-%b %H:%M")

    today_df = spot_df[spot_df.index.date == active_date]
    day_high = round(today_df['high'].max(), 2) if not today_df.empty else round(spot_df['high'].iloc[-1], 2)
    day_low = round(today_df['low'].min(), 2) if not today_df.empty else round(spot_df['low'].iloc[-1], 2)
    orb_df = today_df.between_time('09:15', '09:29') if not today_df.empty else pd.DataFrame()
    orb_high = round(orb_df['high'].max(), 2) if not orb_df.empty else day_high
    orb_low = round(orb_df['low'].min(), 2) if not orb_df.empty else day_low
    
    # 1-मिनट कैंडल के हिसाब से पिछले 30 मिनट की रेंज (-32:-2)
    window = spot_df.iloc[-32:-2]
    r_high, r_low = window['high'].max(), window['low'].min()
    r_size = round(r_high - r_low, 1)
    
    avg_vol = fut_df['volume'].iloc[-32:-2].mean()
    vol_ratio = round(closed_fut['volume'] / avg_vol, 1) if avg_vol > 0 else 0
    vol_spike = vol_ratio >= 1.5
    
    sm_status = smart_money(closed_fut['close'], prev_fut['close'], closed_fut['oi'], prev_fut['oi'])
    vol_2x_tag = volume_signal(closed_fut['volume'], avg_vol)
    
    live_spot_ltp = round(spot_df.iloc[-1]['close'], 2)
    live_fut_ltp = round(fut_df.iloc[-1]['close'], 2)
    fut_basis = round(live_fut_ltp - live_spot_ltp, 1)
    
    above_vwap = live_fut_ltp > active_candle.get('VWAP', fut_df.iloc[-1]['VWAP'])
    below_vwap = live_fut_ltp < active_candle.get('VWAP', fut_df.iloc[-1]['VWAP'])
    ema_bull = active_candle['close'] > active_candle['EMA9'] > active_candle['EMA20']
    ema_bear = active_candle['close'] < active_candle['EMA9'] < active_candle['EMA20']
    st_bull = bool(active_candle['ST_UP'])
    
    mtf_trend = "⚪ Neutral"
    if len(spot_15m) >= 2 and 'EMA9' in spot_15m.columns:
        c15 = spot_15m.iloc[-1]
        if c15['close'] > c15['EMA9'] > c15['EMA20']:
            mtf_trend = "🟢 15m Bullish"
        elif c15['close'] < c15['EMA9'] < c15['EMA20']:
            mtf_trend = "🔴 15m Bearish"
            
    pa_alerts = []
    # हर सेकंड लाइव टिक पर प्राइस एक्शन और ब्रेकआउट ट्रिगर के लिए spot_close में live_spot_ltp डाला गया
    spot_close = live_spot_ltp if not is_test_mode else round(closed_candle['close'], 2)
    is_bull_trap = is_bear_trap = is_pdl_sweep = is_pdh_sweep = False
    if len(today_df) > 15:
        if spot_close > orb_high and prev_candle['close'] <= orb_high:
            pa_alerts.append("🚀 ORB Breakout (Up)")
        elif spot_close < orb_low and prev_candle['close'] >= orb_low:
            pa_alerts.append("🔻 ORB Breakdown (Down)")
        elif prev_candle['high'] > orb_high and spot_close < orb_high:
            pa_alerts.append("⚠️ ORB Bull Trap (Fake Breakout)")
            is_bull_trap = True
        elif prev_candle['low'] < orb_low and spot_close > orb_low:
            pa_alerts.append("⚠️ ORB Bear Trap (Reversal)")
            is_bear_trap = True

    if pdh and pdl:
        if spot_close > pdh and prev_candle['close'] <= pdh:
            pa_alerts.append("🔥 PDH Breakout")
        elif spot_close < pdl and prev_candle['close'] >= pdl:
            pa_alerts.append("❄️ PDL Breakdown")
        elif closed_candle['low'] < pdl and spot_close > pdl:
            pa_alerts.append("⚡ PDL Liquidity Sweep (Bullish Reversal)")
            is_pdl_sweep = True
        elif closed_candle['high'] > pdh and spot_close < pdh:
            pa_alerts.append("⚡ PDH Liquidity Sweep (Bearish Reversal)")
            is_pdh_sweep = True

    step = cfg['strike_step']
    res_strike, sup_strike = round(r_high / step) * step, round(r_low / step) * step
    atm_strike = round(spot_close / step) * step
    
    oc_url = f"{UPSTOX_API}/option/chain"
    ce_diff = pe_diff = ce_gamma = pe_gamma = 0
    total_ce_oi = total_pe_oi = total_ce_chg_oi = total_pe_chg_oi = 0
    total_ce_vol = total_pe_vol = 0
    max_ce_oi = max_ce_strike = max_pe_oi = max_pe_strike = 0
    max_pain_strike = 0
    atm_ce_info = {"ltp": 0, "delta": 0, "iv": 0, "vol": 0}
    atm_pe_info = {"ltp": 0, "delta": 0, "iv": 0, "vol": 0}
    
    try:
        oc_res = SESSION.get(oc_url, headers=HEADERS, params={'instrument_key': cfg['spot_key'], 'expiry_date': cfg['expiry']}, timeout=4).json()
        if oc_res.get('status') == 'success':
            oc_list = oc_res.get('data', [])
            max_pain_strike = calculate_max_pain(oc_list)
            for item in oc_list:
                strike = item['strike_price']
                ce_mkt, pe_mkt = item.get('call_options', {}).get('market_data', {}), item.get('put_options', {}).get('market_data', {})
                ce_grk, pe_grk = item.get('call_options', {}).get('option_greeks', {}), item.get('put_options', {}).get('option_greeks', {})
                
                c_oi, p_oi = ce_mkt.get('oi', 0), pe_mkt.get('oi', 0)
                c_prev_oi, p_prev_oi = ce_mkt.get('prev_oi', c_oi), pe_mkt.get('prev_oi', p_oi)
                c_vol, p_vol = ce_mkt.get('volume', 0), pe_mkt.get('volume', 0)
                
                total_ce_oi += c_oi
                total_pe_oi += p_oi
                total_ce_chg_oi += (c_oi - c_prev_oi)
                total_pe_chg_oi += (p_oi - p_prev_oi)
                total_ce_vol += c_vol
                total_pe_vol += p_vol
                
                if c_oi > max_ce_oi:
                    max_ce_oi, max_ce_strike = c_oi, strike
                if p_oi > max_pe_oi:
                    max_pe_oi, max_pe_strike = p_oi, strike
                    
                if strike == atm_strike:
                    atm_ce_info = {"ltp": ce_mkt.get('ltp', 0), "delta": round(ce_grk.get('delta', 0), 2), "iv": round(ce_grk.get('iv', 0), 1), "vol": round(c_vol / 100000, 2)}
                    atm_pe_info = {"ltp": pe_mkt.get('ltp', 0), "delta": round(pe_grk.get('delta', 0), 2), "iv": round(pe_grk.get('iv', 0), 1), "vol": round(p_vol / 100000, 2)}
                    
                if strike == res_strike:
                    ce_gamma = round(ce_grk.get('gamma', 0), 5)
                    key_ce = f"{name}_{strike}_CE"
                    ce_diff = c_oi - st.session_state.oi_history.get(key_ce, c_oi)
                    st.session_state.oi_history[key_ce] = c_oi
                    
                if strike == sup_strike:
                    pe_gamma = round(pe_grk.get('gamma', 0), 5)
                    key_pe = f"{name}_{strike}_PE"
                    pe_diff = p_oi - st.session_state.oi_history.get(key_pe, p_oi)
                    st.session_state.oi_history[key_pe] = p_oi
    except Exception:
        pass

    straddle_prem = round(atm_ce_info['ltp'] + atm_pe_info['ltp'], 1)
    prev_straddle = st.session_state.straddle_history.get(f"{name}_{atm_strike}", straddle_prem)
    straddle_diff = round(straddle_prem - prev_straddle, 1)
    if straddle_prem > 0:
        st.session_state.straddle_history[f"{name}_{atm_strike}"] = straddle_prem

    pcr = round(total_pe_oi / total_ce_oi, 2) if total_ce_oi > 0 else 0
    chg_pcr = round(total_pe_chg_oi / total_ce_chg_oi, 2) if total_ce_chg_oi > 0 else 0
    vol_pcr = round(total_pe_vol / total_ce_vol, 2) if total_ce_vol > 0 else 0
    
    curr_time = active_candle.name.time() if is_test_mode else datetime.now(IST).time()
    is_expiry = (active_date.strftime("%Y-%m-%d") == cfg['expiry'])
    is_after_1pm = (curr_time >= datetime.strptime("13:00", "%H:%M").time())
    
    is_choppy_time = (
        (datetime.strptime("09:15", "%H:%M").time() <= curr_time <= datetime.strptime("09:25", "%H:%M").time()) or
        (datetime.strptime("12:00", "%H:%M").time() <= curr_time <= datetime.strptime("13:15", "%H:%M").time())
    )
    
    adx_val = round(active_candle['ADX'], 1) if not pd.isna(active_candle['ADX']) else 0
    ema9_val = round(active_candle['EMA9'], 1) if not pd.isna(active_candle['EMA9']) else round((r_high + r_low) / 2, 1)
    
    # --- 1. स्मार्ट और प्रैक्टिकल ब्रेकआउट सिग्नल ---
    signal, gamma_blast = "NEUTRAL", False
    t1 = t2 = 0
    missing_reasons = []

    rsi_val = round(active_candle['RSI'], 1) if not pd.isna(active_candle['RSI']) else 50.0
    is_15m_bull = ("Bullish" in mtf_trend)
    is_15m_bear = ("Bearish" in mtf_trend)
    is_sm_bull = ("Long Buildup" in sm_status or "Short Covering" in sm_status)
    is_sm_bear = ("Short Buildup" in sm_status or "Long Unwinding" in sm_status)

    bull_score = sum([
        rsi_val > 58,
        above_vwap,
        (ema_bull or is_15m_bull),
        (vol_spike or is_sm_bull),
        (adv >= 28 or hw_green >= 3),
        (pcr >= 0.85 or chg_pcr >= 1.0)
    ])

    bear_score = sum([
        rsi_val < 42,
        below_vwap,
        (ema_bear or is_15m_bear),
        (vol_spike or is_sm_bear),
        (dec >= 28 or hw_green <= 1),
        (pcr <= 0.75 or chg_pcr <= 0.8)
    ])

    if r_size <= cfg['max_range'] and adx_val >= 20:
        if spot_close > r_high and not is_bull_trap and bull_score >= 4:
            signal = "BULLISH"
            t1 = round(spot_close + (r_size * 1.5), 1)
            t2 = round(spot_close + (r_size * 2.5), 1)
            if is_expiry and is_after_1pm and ce_gamma >= cfg['gamma_threshold'] and ce_diff < 0:
                gamma_blast = True
        elif spot_close < r_low and not is_bear_trap and bear_score >= 4:
            signal = "BEARISH"
            t1 = round(spot_close - (r_size * 1.5), 1)
            t2 = round(spot_close - (r_size * 2.5), 1)
            if is_expiry and is_after_1pm and pe_gamma >= cfg['gamma_threshold'] and pe_diff < 0:
                gamma_blast = True

    # --- 2. क्विक स्कैल्पिंग लॉजिक (Missing 'scalp_dir' और 'scalp_msg' के लिए) ---
    scalp_dir = "NONE"
    scalp_msg = ""
    if signal == "NEUTRAL" and not is_choppy_time:
        if (spot_close > r_high or is_pdl_sweep or is_bear_trap) and above_vwap and ema_bull and rsi_val > 55:
            scalp_dir = "BULLISH"
            scalp_msg = f"⚡ तेज़ कॉल स्कैल्प (CE): VWAP + EMA9 के ऊपर मोमेंटम (RSI {rsi_val})"
        elif (spot_close < r_low or is_pdh_sweep or is_bull_trap) and below_vwap and ema_bear and rsi_val < 45:
            scalp_dir = "BEARISH"
            scalp_msg = f"⚡ तेज़ पुट स्कैल्प (PE): VWAP + EMA9 के नीचे दबाव (RSI {rsi_val})"

    if signal == "NEUTRAL":
        if r_size > cfg['max_range']:
            missing_reasons.append(f"रेंज बड़ी है ({r_size} > {cfg['max_range']})")
        if adx_val < 20:
            missing_reasons.append(f"ADX कमज़ोर ({adx_val} < 20)")
        if r_low <= spot_close <= r_high:
            missing_reasons.append("प्राइस 30m रेंज के अंदर है")
        if spot_close > r_high and bull_score < 4:
            missing_reasons.append(f"Bull स्कोर कम ({bull_score}/6)")
        if spot_close < r_low and bear_score < 4:
            missing_reasons.append(f"Bear स्कोर कम ({bear_score}/6)")

    wait_msg = " | ".join(missing_reasons) if missing_reasons else "ब्रेकआउट की प्रतीक्षा करें"
    if 'scalp_reason' not in locals(): scalp_reason = ""
    if 'scalp_t' not in locals(): scalp_t = 0
    if 'scalp_sl' not in locals(): scalp_sl = 0
    if 'scalp_dir' not in locals(): scalp_dir = "NONE"
    
    return {
        "status": "ok",
        "sim_time": sim_time_str,
        "spot": spot_close,
        "fut_ltp": live_fut_ltp,
        "fut_basis": fut_basis,
        "day_high": day_high,
        "day_low": day_low,
        "pdh": pdh,
        "pdl": pdl,
        "orb_high": orb_high,
        "orb_low": orb_low,
        "r_high": round(r_high, 2),
        "r_low": round(r_low, 2),
        "r_size": r_size,
        "rsi": rsi_val,
        "adx": adx_val,
        "ema9": ema9_val,
        "ema_bull": ema_bull,
        "ema_bear": ema_bear,
        "st_bull": st_bull,
        "mtf_trend": mtf_trend,
        "above_vwap": above_vwap,
        "below_vwap": below_vwap,
        "vol_spike": vol_spike,
        "vol_ratio": vol_ratio,
        "vol_2x_tag": vol_2x_tag,
        "sm_status": sm_status,
        "pa_alerts": pa_alerts,
        "pcr": pcr,
        "chg_pcr": chg_pcr,
        "vol_pcr": vol_pcr,
        "ce_vol_cr": round(total_ce_vol / 10000000, 2),
        "pe_vol_cr": round(total_pe_vol / 10000000, 2),
        "max_ce_strike": max_ce_strike,
        "max_pe_strike": max_pe_strike,
        "max_pain": max_pain_strike,
        "straddle_prem": straddle_prem,
        "straddle_diff": straddle_diff,
        "atm_strike": atm_strike,
        "atm_ce": atm_ce_info,
        "atm_pe": atm_pe_info,
        "res_strike": res_strike,
        "sup_strike": sup_strike,
        "ce_diff": ce_diff,
        "pe_diff": pe_diff,
        "ce_gamma": ce_gamma,
        "pe_gamma": pe_gamma,
        "is_choppy_time": is_choppy_time,
        "signal": signal,
        "gamma_blast": gamma_blast,
        "sl": round((r_high + r_low) / 2, 1),
        "t1": t1,
        "t2": t2,
        "scalp_dir": scalp_dir,
        "scalp_reason": scalp_reason,
        "scalp_t": scalp_t,
        "scalp_sl": scalp_sl,
        "bull_pts": bull_score,
        "bear_pts": bear_score,
        "wait_msg": wait_msg
    }
    
        # --- 1. स्मार्ट और प्रैक्टिकल ब्रेकआउट सिग्नल (Scoring + Core Trigger) ---
    signal, gamma_blast = "NEUTRAL", False
    t1 = t2 = 0
    sl_val = round((r_high + r_low) / 2, 1)
    missing_reasons = []

    rsi_val = round(active_candle['RSI'], 1) if not pd.isna(active_candle['RSI']) else 50.0
    is_15m_bull = ("Bullish" in mtf_trend)
    is_15m_bear = ("Bearish" in mtf_trend)
    is_sm_bull = ("Long Buildup" in sm_status or "Short Covering" in sm_status)
    is_sm_bear = ("Short Buildup" in sm_status or "Long Unwinding" in sm_status)

    # मास्टर सेंटिमेंट और ब्रेकआउट स्कोर (7 पॉइंट्स सिस्टम)
    bull_score = sum([
        rsi_val > 56,
        above_vwap,
        ema_bull,
        is_15m_bull,
        (vol_spike or is_sm_bull),
        (adv >= 28 or hw_green >= 3),
        (pcr >= 1.0 or chg_pcr >= 1.0)
    ])

    bear_score = sum([
        rsi_val < 44,
        below_vwap,
        ema_bear,
        is_15m_bear,
        (vol_spike or is_sm_bear),
        (dec >= 28 or hw_green <= 1),
        (0 < pcr <= 0.85 or 0 < chg_pcr <= 0.85)
    ])

    if r_size <= cfg['max_range'] and adx_val >= 20:
        if spot_close > r_high and not is_bull_trap and bull_score >= 4:
            signal = "BULLISH"
            t1 = round(spot_close + (r_size * 1.5), 1)
            t2 = round(spot_close + (r_size * 2.5), 1)
            if is_expiry and is_after_1pm and ce_gamma >= cfg['gamma_threshold'] and ce_diff < 0:
                gamma_blast = True
        elif spot_close < r_low and not is_bear_trap and bear_score >= 4:
            signal = "BEARISH"
            t1 = round(spot_close - (r_size * 1.5), 1)
            t2 = round(spot_close - (r_size * 2.5), 1)
            if is_expiry and is_after_1pm and pe_gamma >= cfg['gamma_threshold'] and pe_diff < 0:
                gamma_blast = True

    # --- 2. क्विक स्कैल्पिंग लॉजिक (आपके UI के CALL SCALP / PUT SCALP के साथ 100% मैच) ---
    scalp_dir, scalp_reason = "NONE", ""
    scalp_t = scalp_sl = 0
    scalp_pts = round(cfg['max_range'] * 0.6, 1)
    scalp_sl_pts = round(cfg['max_range'] * 0.4, 1)

    if signal == "NEUTRAL" and not is_choppy_time:
        if (spot_close > r_high or is_pdl_sweep or is_bear_trap) and above_vwap and ema_bull and rsi_val > 55:
            scalp_dir, scalp_reason = "CALL SCALP", "VWAP + 9 EMA Breakout"
        elif (spot_close < r_low or is_pdh_sweep or is_bull_trap) and below_vwap and ema_bear and rsi_val < 45:
            scalp_dir, scalp_reason = "PUT SCALP", "VWAP + 9 EMA Breakdown"
        elif is_15m_bear and below_vwap and spot_close < ema9_val and rsi_val < 42 and adx_val >= 22:
            scalp_dir, scalp_reason = "PUT SCALP", "15m Trend + 9 EMA Bounce"
        elif is_15m_bull and above_vwap and spot_close > ema9_val and rsi_val > 58 and adx_val >= 22:
            scalp_dir, scalp_reason = "CALL SCALP", "15m Trend + 9 EMA Bounce"

    if scalp_dir == "CALL SCALP":
        scalp_t = round(spot_close + scalp_pts, 1)
        scalp_sl = round(spot_close - scalp_sl_pts, 1)
    elif scalp_dir == "PUT SCALP":
        scalp_t = round(spot_close - scalp_pts, 1)
        scalp_sl = round(spot_close + scalp_sl_pts, 1)

    if signal == "NEUTRAL":
        if r_size > cfg['max_range']:
            missing_reasons.append(f"रेंज बड़ी ({r_size}>{cfg['max_range']})")
        if adx_val < 20:
            missing_reasons.append(f"ADX कम ({adx_val}<20)")
        if r_low <= spot_close <= r_high:
            missing_reasons.append("प्राइस 30m रेंज में है")
        if spot_close > r_high and bull_score < 4:
            missing_reasons.append(f"Bull स्कोर {bull_score}/7")
        if spot_close < r_low and bear_score < 4:
            missing_reasons.append(f"Bear स्कोर {bear_score}/7")

    wait_msg = " | ".join(missing_reasons) if missing_reasons else "ब्रेकआउट की प्रतीक्षा करें"

    return {
        "status": "ok",
        "sim_time": sim_time_str,
        "spot": spot_close,
        "fut_ltp": live_fut_ltp,
        "fut_basis": fut_basis,
        "day_high": day_high,
        "day_low": day_low,
        "pdh": pdh,
        "pdl": pdl,
        "orb_high": orb_high,
        "orb_low": orb_low,
        "r_high": round(r_high, 2),
        "r_low": round(r_low, 2),
        "r_size": r_size,
        "rsi": rsi_val,
        "adx": adx_val,
        "ema9": ema9_val,
        "ema_bull": ema_bull,
        "ema_bear": ema_bear,
        "st_bull": st_bull,
        "mtf_trend": mtf_trend,
        "above_vwap": above_vwap,
        "below_vwap": below_vwap,
        "vol_spike": vol_spike,
        "vol_ratio": vol_ratio,
        "vol_2x_tag": vol_2x_tag,
        "sm_status": sm_status,
        "pa_alerts": pa_alerts,
        "pcr": pcr,
        "chg_pcr": chg_pcr,
        "vol_pcr": vol_pcr,
        "ce_vol_cr": round(total_ce_vol / 10000000, 2),
        "pe_vol_cr": round(total_pe_vol / 10000000, 2),
        "max_ce_strike": max_ce_strike,
        "max_pe_strike": max_pe_strike,
        "max_pain": max_pain_strike,
        "straddle_prem": straddle_prem,
        "straddle_diff": straddle_diff,
        "atm_strike": atm_strike,
        "atm_ce": atm_ce_info,
        "atm_pe": atm_pe_info,
        "res_strike": res_strike,
        "sup_strike": sup_strike,
        "ce_diff": ce_diff,
        "pe_diff": pe_diff,
        "ce_gamma": ce_gamma,
        "pe_gamma": pe_gamma,
        "is_choppy_time": is_choppy_time,
        "signal": signal,
        "gamma_blast": gamma_blast,
        "sl": sl_val,
        "t1": t1,
        "t2": t2,
        "scalp_dir": scalp_dir,
        "scalp_reason": scalp_reason,
        "scalp_t": scalp_t,
        "scalp_sl": scalp_sl,
        "bull_pts": bull_score,
        "bear_pts": bear_score,
        "wait_msg": wait_msg
    }
    # अगर सिग्नल NEUTRAL है, तो डैशबोर्ड पर सटीक कारण दिखाने के लिए:
    if signal == "NEUTRAL":
        if r_size > cfg['max_range']:
            missing_reasons.append(f"रेंज बड़ी है ({r_size} > {cfg['max_range']})")
        if adx_val < 20:
            missing_reasons.append(f"ADX कमज़ोर ({adx_val} < 20)")
        if r_low <= spot_close <= r_high:
            missing_reasons.append("प्राइस 30m रेंज के अंदर है")
        if spot_close > r_high and bull_score < 4:
            missing_reasons.append(f"Bull स्कोर कम ({bull_score}/6)")
        if spot_close < r_low and bear_score < 4:
            missing_reasons.append(f"Bear स्कोर कम ({bear_score}/6)")

    wait_msg = " | ".join(missing_reasons) if missing_reasons else "ब्रेकआउट की प्रतीक्षा करें"

    return {
        "status": "ok",
        "sim_time": sim_time_str,
        "spot": spot_close,
        "fut_ltp": live_fut_ltp,
        "fut_basis": fut_basis,
        "day_high": day_high,
        "day_low": day_low,
        "pdh": pdh,
        "pdl": pdl,
        "orb_high": orb_high,
        "orb_low": orb_low,
        "r_high": round(r_high, 2),
        "r_low": round(r_low, 2),
        "r_size": r_size,
        "rsi": rsi_val,
        "adx": adx_val,
        "ema9": ema9_val,
        "ema_bull": ema_bull,
        "ema_bear": ema_bear,
        "st_bull": st_bull,
        "mtf_trend": mtf_trend,
        "above_vwap": above_vwap,
        "below_vwap": below_vwap,
        "vol_spike": vol_spike,
        "vol_ratio": vol_ratio,
        "vol_2x_tag": vol_2x_tag,
        "sm_status": sm_status,
        "pa_alerts": pa_alerts,
        "pcr": pcr,
        "chg_pcr": chg_pcr,
        "vol_pcr": vol_pcr,
        "ce_vol_cr": round(total_ce_vol / 10000000, 2),
        "pe_vol_cr": round(total_pe_vol / 10000000, 2),
        
        "max_ce_strike": max_ce_strike,
        "max_pe_strike": max_pe_strike,
        "max_pain": max_pain_strike,
        "straddle_prem": straddle_prem,
        "straddle_diff": straddle_diff,
        "atm_strike": atm_strike,
        "atm_ce": atm_ce_info,
        "atm_pe": atm_pe_info,
        "res_strike": res_strike,
        "sup_strike": sup_strike,
        "ce_diff": ce_diff,
        "pe_diff": pe_diff,
        "ce_gamma": ce_gamma,
        "pe_gamma": pe_gamma,
        "is_choppy_time": is_choppy_time,
        "signal": signal,
        "bull_score": bull_score,
        "bear_score": bear_score,
        "bull_pts": bull_score,
        "bear_pts": bear_score,
        
        "wait_msg": wait_msg,
        "t1": t1,
        "t2": t2,
        "gamma_blast": gamma_blast
    }
    
    # ==================================
    # 🎯 MASTER LIVE SENTIMENT (आपके मौजूदा 6-7 इंडिकेटर्स का निचोड़)
    # ==============================================================================

    # 1. आपके Option Chain और अन्य इंडिकेटर्स से लाइव पॉइंट्स जोड़ना
    bullish_signals = 0
    bearish_signals = 0

    # --- Option Chain (जो आपके कोड में पहले से चल रहे हैं) ---
    if 'total_pe_oi' in locals() and 'total_ce_oi' in locals() and total_ce_oi > 0:
        if (total_pe_oi / total_ce_oi) > 1.05: bullish_signals += 1
        elif (total_pe_oi / total_ce_oi) < 0.90: bearish_signals += 1

    if 'total_pe_chg_oi' in locals() and 'total_ce_chg_oi' in locals():
        if total_pe_chg_oi > total_ce_chg_oi: bullish_signals += 1
        elif total_ce_chg_oi > total_pe_chg_oi: bearish_signals += 1

    if 'pe_diff' in locals() and 'ce_diff' in locals():
        if pe_diff > ce_diff: bullish_signals += 1
        elif ce_diff > pe_diff: bearish_signals += 1

    if 'total_pe_vol' in locals() and 'total_ce_vol' in locals():
        if total_pe_vol > total_ce_vol: bullish_signals += 1
        elif total_ce_vol > total_pe_vol: bearish_signals += 1

    # --- आपके कोड के बाकी सभी लगे हुए इंडिकेटर्स (Auto-Scan) ---
    # यह लूप आपके कोड के उन सभी वेरिएबल्स को खुद पकड़ लेगा जिनमें Bullish/Bearish/Buy/Sell लिखा है
    checked_keys = set()
    for var_name, var_val in list(locals().items()):
        if var_name.startswith("_") or var_name in checked_keys:
            continue
        val_str = str(var_val).strip().lower()
        if val_str in ["bullish", "strong bullish", "buy", "strong buy", "positive", "uptrend"]:
            bullish_signals += 1
            checked_keys.add(var_name)
        elif val_str in ["bearish", "strong bearish", "sell", "strong sell", "negative", "downtrend"]:
            bearish_signals += 1
            checked_keys.add(var_name)

    # 2. लाइव बदलाव पकड़ना (डेटा किस तरफ झुक रहा है?)
    net_sentiment = bullish_signals - bearish_signals

    if "prev_net_sentiment" not in st.session_state:
        st.session_state.prev_net_sentiment = net_sentiment

    if net_sentiment > st.session_state.prev_net_sentiment:
        live_direction = "⬆️ डेटा POSITIVE हो रहा है"
    elif net_sentiment < st.session_state.prev_net_sentiment:
        live_direction = "⬇️ डेटा NEGATIVE हो रहा है"
    else:
        live_direction = "⏸️ डेटा स्थिर (Steady)"

    st.session_state.prev_net_sentiment = net_sentiment


        # ==============================================================================
    # 🎯 MASTER LIVE SENTIMENT + SMART MONEY FILTER (सही data['...'] Keys के साथ)
    # ==============================================================================
    bullish_signals = 0
    bearish_signals = 0

    # 1. Total PCR चेक (Bearish < 0.85, Bullish > 1.05)
    if data['pcr'] > 1.05:
        bullish_signals += 2
    elif 0 < data['pcr'] < 0.85:
        bearish_signals += 2

    # 2. Intraday Change PCR चेक
    if data['chg_pcr'] > 1.05:
        bullish_signals += 1
    elif 0 < data['chg_pcr'] < 0.85:
        bearish_signals += 1

    # 3. VWAP पोजीशन (सबसे मज़बूत इंट्राडे ट्रेंड)
    if data['above_vwap']:
        bullish_signals += 2
    elif data['below_vwap']:
        bearish_signals += 2

    # 4. 15m Multi-Timeframe (MTF) ट्रेंड
    if "Bullish" in data['mtf_trend']:
        bullish_signals += 2
    elif "Bearish" in data['mtf_trend']:
        bearish_signals += 2

    # 5. Futures Smart Money (Long Buildup / Short Buildup)
    if "Long Buildup" in data['sm_status'] or "Short Covering" in data['sm_status']:
        bullish_signals += 2
    elif "Short Buildup" in data['sm_status'] or "Long Unwinding" in data['sm_status']:
        bearish_signals += 2

    # 6. 1m EMA और RSI मोमेंटम
    if data['ema_bull'] and data['rsi'] > 55:
        bullish_signals += 1
    elif data['ema_bear'] and data['rsi'] < 45:
        bearish_signals += 1

    # 7. ATM OI Pressure (pe_diff vs ce_diff)
    if data['pe_diff'] > data['ce_diff']:
        bullish_signals += 1
    elif data['ce_diff'] > data['pe_diff']:
        bearish_signals += 1

    net_sentiment = bullish_signals - bearish_signals

    # --- फाइनल सेंटिमेंट निर्णय ---
    if net_sentiment > 1:
        final_signal = "LIVE SENTIMENT: POSITIVE (तेज़ी / CALL) 🟢"
        sub_detail = f"पॉजिटिव इंडिकेटर्स: {bullish_signals}  |  नेगेटिव इंडिकेटर्स: {bearish_signals}"
        bg_col = "#0b381e"
        border_col = "#00e676"
    elif net_sentiment < -1:
        final_signal = "LIVE SENTIMENT: NEGATIVE (मंदी / PUT) 🔴"
        sub_detail = f"नेगेटिव इंडिकेटर्स: {bearish_signals}  |  पॉजिटिव इंडिकेटर्स: {bullish_signals}"
        bg_col = "#3b0e13"
        border_col = "#ff5252"
    else:
        final_signal = "LIVE SENTIMENT: NEUTRAL (बराबर) 🟡"
        sub_detail = f"पॉजिटिव: {bullish_signals}  |  नेगेटिव: {bearish_signals} (दोनों तरफ बराबर दबाव)"
        bg_col = "#2b2918"
        border_col = "#ffd54f"
        
    
    # 4. Option Volume Pressure (PE Vol vs CE Vol)
    if 'total_pe_vol' in locals() and 'total_ce_vol' in locals():
        if total_pe_vol > total_ce_vol:
            bullish_signals += 1
        elif total_ce_vol > total_pe_vol:
            bearish_signals += 1

    # 5. आपके बाकी लगे हुए सभी इंडिकेटर्स की ऑटो-गिनती (VWAP, EMA, ST, Futures आदि)
    checked_keys = set()
    for var_name, var_val in list(locals().items()):
        if var_name.startswith("_") or var_name in checked_keys:
            continue
        val_str = str(var_val).strip().lower()
        if val_str in ["bullish", "strong bullish", "buy", "strong buy", "positive", "uptrend"]:
            bullish_signals += 1
            checked_keys.add(var_name)
        elif val_str in ["bearish", "strong bearish", "sell", "strong sell", "negative", "downtrend"]:
            bearish_signals += 1
            checked_keys.add(var_name)

    # 6. इंडेक्स का नाम पहचानना (NIFTY या SENSEX)
    idx_name = "INDEX"
    for k in ["index_name", "symbol", "name", "idx"]:
        if k in locals() and isinstance(locals()[k], str):
            idx_name = locals()[k].upper()
            break

    # 7. लाइव बदलाव (Live Direction Shift) पकड़ना
    net_sentiment = bullish_signals - bearish_signals
    state_key = f"prev_sent_{idx_name}"

    if state_key not in st.session_state:
        st.session_state[state_key] = net_sentiment

    if net_sentiment > st.session_state[state_key]:
        live_dir = "⬆️ POSITIVE हो रहा है"
    elif net_sentiment < st.session_state[state_key]:
        live_dir = "⬇️ NEGATIVE हो रहा है"
    else:
        live_dir = "⏸️ स्थिर"

    st.session_state[state_key] = net_sentiment
        # ==============================================================================
    # 🎯 MASTER SENTIMENT CALCULATION (10 असली पैरामीटर्स + स्मार्ट मनी)
    # ==============================================================================
    bull_pts = 0
    bear_pts = 0

    # 1. Option Chain: Total PCR
    if pcr > 1.05: bull_pts += 1
    elif 0 < pcr < 0.90: bear_pts += 1

    # 2. Option Chain: Intraday OI Change + Smart Money (Short Covering / Unwinding)
    if total_pe_chg_oi > total_ce_chg_oi: bull_pts += 1
    elif total_ce_chg_oi > total_pe_chg_oi: bear_pts += 1

    if total_ce_chg_oi < 0 and total_pe_chg_oi > 0:
        bull_pts += 2   # Short Covering (तेज़ पलटी)
    elif total_pe_chg_oi < 0 and total_ce_chg_oi > 0:
        bear_pts += 2   # Long Unwinding (तेज़ गिरावट)

    # 3. Option Chain: OI Difference और Volume Pressure
    if pe_diff > ce_diff: bull_pts += 1
    elif ce_diff > pe_diff: bear_pts += 1

    if total_pe_vol > total_ce_vol: bull_pts += 1
    elif total_ce_vol > total_pe_vol: bear_pts += 1

    # 4. चार्ट ट्रेंड (VWAP, EMA 9/20, Supertrend, 15m MTF)
    if above_vwap: bull_pts += 1
    elif below_vwap: bear_pts += 1

    if ema_bull: bull_pts += 1
    elif ema_bear: bear_pts += 1

    if st_bull: bull_pts += 1
    else: bear_pts += 1

    if "Bullish" in mtf_trend: bull_pts += 1
    elif "Bearish" in mtf_trend: bear_pts += 1

    # 5. Futures Smart Money और Market Breadth (Adv/Dec + Heavyweights)
    if "Smart IN" in sm_status or "Covering" in sm_status: bull_pts += 1
    elif "Smart OUT" in sm_status or "Bhag rahe" in sm_status: bear_pts += 1

    if adv > dec: bull_pts += 1
    elif dec > adv: bear_pts += 1

    if hw_green >= 3: bull_pts += 1
    elif hw_green <= 1: bear_pts += 1
    # ==============================================================================
    # --- 2. तेज़ SCALPING सिग्नल इंजन (मुख्य ब्रेकआउट से पहले आने वाले सेटअप्स) ---
    scalp_dir = "NONE"
    scalp_reason = ""
    scalp_t = scalp_sl = 0
    scalp_pts = 15 if name == "NIFTY" else 45
    scalp_sl_pts = 10 if name == "NIFTY" else 30

    is_green_candle = closed_candle['close'] > closed_candle['open']
    is_red_candle = closed_candle['close'] < closed_candle['open']
    ema9_touch_bull = (closed_candle['low'] <= closed_candle['EMA9']) and (spot_close > closed_candle['EMA9']) and is_green_candle
    ema9_touch_bear = (closed_candle['high'] >= closed_candle['EMA9']) and (spot_close < closed_candle['EMA9']) and is_red_candle

    if is_pdl_sweep or is_bear_trap:
        scalp_dir, scalp_reason = "CALL SCALP", "PDL Sweep / ORB Trap Reversal"
    elif is_pdh_sweep or is_bull_trap:
        scalp_dir, scalp_reason = "PUT SCALP", "PDH Sweep / ORB Trap Reversal"
    elif ("Smart IN" in sm_status or "Covering" in sm_status) and vol_2x_tag != "" and above_vwap and is_green_candle:
        scalp_dir, scalp_reason = "CALL SCALP", "Smart IN + Vol 2x Burst"
    elif "Smart OUT" in sm_status and vol_2x_tag != "" and below_vwap and is_red_candle:
        scalp_dir, scalp_reason = "PUT SCALP", "Smart OUT + Vol 2x Burst"
    elif adx_val >= 20 and above_vwap and ema_bull and ema9_touch_bull and closed_candle['RSI'] > 55:
        scalp_dir, scalp_reason = "CALL SCALP", "9 EMA Trend Bounce"
    elif adx_val >= 20 and below_vwap and ema_bear and ema9_touch_bear and closed_candle['RSI'] < 45:
        scalp_dir, scalp_reason = "PUT SCALP", "9 EMA Trend Bounce"

    if scalp_dir == "CALL SCALP":
        scalp_t = round(spot_close + scalp_pts, 1)
        scalp_sl = round(spot_close - scalp_sl_pts, 1)
    elif scalp_dir == "PUT SCALP":
        scalp_t = round(spot_close - scalp_pts, 1)
        scalp_sl = round(spot_close + scalp_sl_pts, 1)

    return {
        "status": "ok", "spot": live_spot_ltp, "day_high": day_high, "day_low": day_low, "sim_time": sim_time_str,
        "pdh": pdh, "pdl": pdl, "orb_high": orb_high, "orb_low": orb_low, "r_high": round(r_high, 2), "r_low": round(r_low, 2), "r_size": r_size,
        "rsi": round(closed_candle['RSI'], 1) if not pd.isna(closed_candle['RSI']) else 0,
        "adx": adx_val, "ema9": ema9_val,
        "ema_bull": ema_bull, "ema_bear": ema_bear, "above_vwap": above_vwap, "st_bull": st_bull,
        "mtf_trend": mtf_trend, "pa_alerts": pa_alerts,
        "vol_spike": vol_spike, "vol_ratio": vol_ratio, "vol_2x_tag": vol_2x_tag,
        "sm_status": sm_status, "fut_basis": fut_basis,
        "pcr": pcr, "chg_pcr": chg_pcr, "vol_pcr": vol_pcr,
        "ce_vol_cr": round(total_ce_vol / 10000000, 2), "pe_vol_cr": round(total_pe_vol / 10000000, 2),
        "max_ce_strike": max_ce_strike, "max_pe_strike": max_pe_strike, "max_pain": max_pain_strike,
        "atm_strike": atm_strike, "straddle_prem": straddle_prem, "straddle_diff": straddle_diff,
        "atm_ce": atm_ce_info, "atm_pe": atm_pe_info, "res_strike": res_strike, "sup_strike": sup_strike,
        "ce_diff": ce_diff, "pe_diff": pe_diff, "ce_gamma": ce_gamma, "pe_gamma": pe_gamma,
        "signal": signal, "gamma_blast": gamma_blast, "is_choppy_time": is_choppy_time,
        "sl": round((r_high + r_low) / 2, 1), "t1": t1, "t2": t2,
        "scalp_dir": scalp_dir, "scalp_reason": scalp_reason, "scalp_t": scalp_t, "scalp_sl": scalp_sl,        "bull_pts": bull_pts, "bear_pts": bear_pts
        
    }
    st.title("⚡ Nifty & Sensex Pro Intraday + Gamma Blast Scanner")
mode_badge = "🧪 ऑफ-मार्केट टेस्टिंग मोड" if test_mode else f"🔴 लाइव मोड | रिफ्रेश रेट: {refresh_sec}s"
top_c1, top_c2 = st.columns([4, 1])
top_c1.caption(f"अंतिम अपडेट: {datetime.now(IST).strftime('%d-%b-%Y %H:%M:%S')} IST | {mode_badge}")
if top_c2.button("🔄 Refresh"):
    st.rerun()    
if not access_token:
    st.warning("👈 शुरू करने के लिए कृपया बाईं तरफ (Sidebar) अपना **Upstox Access Token** पेस्ट करें।")
    st.stop()

df_stocks, adv, dec, hw_green, sectors_data, stock_err = get_market_and_sectors_data(is_test_mode=test_mode)
if stock_err:
    st.error(f"⚠️ डेटा लोड करने में समस्या: {stock_err}")
    st.stop()

vix_info = sectors_data.get("India VIX", {})
if vix_info and abs(vix_info.get("pct", 0)) >= 4.0:
    st.warning(f"🌪️ **VIX Volatility Alert:** India VIX आज `{vix_info['pct']:+}%` ({vix_info['ltp']}) हिला है — बड़े स्टॉप-लॉस और सावधानी से ट्रेड करें!")

with st.sidebar:
    st.divider()
    st.subheader("🌡️ India VIX & Sector Pulse")
    if sectors_data:
        s_cols = st.columns(2)
        for idx, (s_name, s_val) in enumerate(sectors_data.items()):
            with s_cols[idx % 2]:
                st.metric(s_name, f"{s_val['ltp']}", f"{s_val['pct']:+}%")
    st.divider()
    st.subheader("📈 Market Breadth (Nifty 50)")
    c1, c2, c3 = st.columns(3)
    c1.metric("🟢 Adv", adv)
    c2.metric("🔴 Dec", dec)
    c3.metric("🏋️ H.Wts", f"{hw_green}/4")
    st.divider()
    st.subheader("📋 Nifty 50 Live Movers")
    if not df_stocks.empty:
        st.dataframe(df_stocks, use_container_width=True, height=340, hide_index=True)

nifty_data = analyze_index("NIFTY", CONFIG["NIFTY"], adv, dec, hw_green, access_token, is_test_mode=test_mode, test_limit=test_candle_limit)
sensex_data = analyze_index("SENSEX", CONFIG["SENSEX"], adv, dec, hw_green, access_token, is_test_mode=test_mode, test_limit=test_candle_limit)

both_aligned = (
    nifty_data.get("status") == "ok" and sensex_data.get("status") == "ok" and
    nifty_data["signal"] != "NEUTRAL" and nifty_data["signal"] == sensex_data["signal"]
)

col_nifty, col_sensex = st.columns(2)
trigger_sound = False

for idx_name, data, col in [("NIFTY", nifty_data, col_nifty), ("SENSEX", sensex_data, col_sensex)]:
    with col:
        time_tag = f" | 🕒 कैंडल: {data.get('sim_time', '')}" if test_mode else ""
        st.subheader(f"🎯 {idx_name} लाइव एनालिसिस (Exp: {CONFIG[idx_name]['expiry']}{time_tag})")
        if data["status"] == "waiting":
            st.info(data["msg"])
            continue
                # --- 🎯 MASTER LIVE SENTIMENT BOX ---
        b_pts = data.get("bull_pts", 0)
        s_pts = data.get("bear_pts", 0)
        
        # India VIX का असर जोड़ना (VIX गिरे = तेज़ी, VIX तेज़ी से बढ़े = मंदी)
        vix_pct = sectors_data.get("India VIX", {}).get("pct", 0)
        if vix_pct <= -2.0: b_pts += 1
        elif vix_pct >= 3.0: s_pts += 1

        net_sent = b_pts - s_pts
        s_key = f"prev_sent_{idx_name}"
        if s_key not in st.session_state:
            st.session_state[s_key] = net_sent

        if net_sent > st.session_state[s_key]:
            dir_txt = "⬆️ POSITIVE हो रहा है"
        elif net_sent < st.session_state[s_key]:
            dir_txt = "⬇️ NEGATIVE हो रहा है"
        else:
            dir_txt = "⏸️ स्थिर"
        st.session_state[s_key] = net_sent

        if net_sent > 0:
            st.success(f"**🎯 {idx_name} SENTIMENT: POSITIVE (तेज़ी / CALL) 🟢** | {dir_txt} (पॉजिटिव: {b_pts}, नेगेटिव: {s_pts})")
        elif net_sent < 0:
            st.error(f"**🎯 {idx_name} SENTIMENT: NEGATIVE (मंदी / PUT) 🔴** | {dir_txt} (नेगेटिव: {s_pts}, पॉजिटिव: {b_pts})")
        else:
            st.warning(f"**🎯 {idx_name} SENTIMENT: NEUTRAL (साइडवेज़) 🟡** | {dir_txt} (पॉजिटिव: {b_pts}, नेगेटिव: {s_pts})")
            
            
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Spot (Live 1m)", f"₹{data['spot']}", delta=f"Basis: {data['fut_basis']:+}")
        m2.metric("30m Range", f"{data['r_size']} pts", delta=f"Max: {CONFIG[idx_name]['max_range']}", delta_color="off")
        m3.metric("RSI (14)", data["rsi"])
        m4.metric("ADX Strength", data["adx"], delta="Strong" if data["adx"] >= 20 else "Weak", delta_color="normal" if data["adx"] >= 20 else "off")
        
        st.markdown(f"**📍 Key Levels:** Day H/L: `{data['day_high']}` / `{data['day_low']}` | ORB (15m): `{data['orb_high']}` / `{data['orb_low']}` | Prev Day H/L: `{data['pdh']}` / `{data['pdl']}`")
        
        if data["pa_alerts"]:
            st.markdown(f"**🚨 Price Action Alerts:** {' | '.join(data['pa_alerts'])}")
            
        ema_txt = "🟢 Bullish (9>20)" if data['ema_bull'] else ("🔴 Bearish (9<20)" if data['ema_bear'] else "⚪ Sideways")
        st_txt = "🟢 Buy" if data['st_bull'] else "🔴 Sell"
        vol_badge = f" **{data['vol_2x_tag']}**" if data['vol_2x_tag'] else ""
        
        st.markdown(f"**📊 Trend & Vol:** 30m रेंज `{data['r_low']}-{data['r_high']}` | VWAP: {'🟢 ऊपर' if data['above_vwap'] else '🔴 नीचे'} | EMA: {ema_txt} | ST(7,3): {st_txt} | MTF: {data['mtf_trend']} | Fut Vol: **{'✅' if data['vol_spike'] else '⚪'} {data['vol_ratio']}x**{vol_badge}")
        st.markdown(f"**🏦 Futures Smart Money (1m Live):** **{data['sm_status']}**") 
        pcr_status = "🟢 Bullish" if data['pcr'] >= 1.1 else ("🔴 Bearish" if data['pcr'] <= 0.8 else "⚪ Neutral")
        straddle_status = "⚠️ IV Crush (प्रीमियम गिर रहा)" if data['straddle_diff'] < -2 else ("🔥 Expansion" if data['straddle_diff'] > 2 else "⚪ Stable")
        st.markdown(f"**⛓️ Option Chain:** Total PCR `{data['pcr']}` ({pcr_status}) | Chg PCR: `{data['chg_pcr']}` | Vol PCR: `{data['vol_pcr']}` (PE `{data['pe_vol_cr']}Cr` vs CE `{data['ce_vol_cr']}Cr`)")
        st.markdown(f"**🧱 OI & Straddle:** Max Call Res: `{data['max_ce_strike']} CE` | Max Put Sup: `{data['max_pe_strike']} PE` | Max Pain: `{data['max_pain']}` | ATM Straddle: `₹{data['straddle_prem']}` (`{data['straddle_diff']:+}`, {straddle_status})")
        st.markdown(f"**🎯 ATM ({data['atm_strike']}):** CE `₹{data['atm_ce']['ltp']}` (Δ {data['atm_ce']['delta']}, IV {data['atm_ce']['iv']}%, Vol {data['atm_ce']['vol']}L) | PE `₹{data['atm_pe']['ltp']}` (Δ {data['atm_pe']['delta']}, IV {data['atm_pe']['iv']}%, Vol {data['atm_pe']['vol']}L)  \n**⚡ Breakout OI/Gamma:** Res `{data['res_strike']} CE` (OI `{data['ce_diff']:+}`, Γ `{data['ce_gamma']}`) | Sup `{data['sup_strike']} PE` (OI `{data['pe_diff']:+}`, Γ `{data['pe_gamma']}`)")
        st.divider()

        # --- नया बॉक्स: QUICK SCALP ALERT ---
        if data["scalp_dir"] != "NONE":
            opt_side = f"{data['atm_strike']} CE @ ₹{data['atm_ce']['ltp']}" if data["scalp_dir"] == "CALL SCALP" else f"{data['atm_strike']} PE @ ₹{data['atm_pe']['ltp']}"
            st.info(f"⚡ **QUICK {data['scalp_dir']} ({data['scalp_reason']})** | Buy `{opt_side}` | Scalp Target: `{data['scalp_t']}` | Scalp SL: `{data['scalp_sl']}`")
            scalp_log_id = f"{idx_name}_{data['sim_time']}_{data['scalp_dir']}"
            if not any(x['id'] == scalp_log_id for x in st.session_state.signal_logs):
                st.session_state.signal_logs.insert(0, {
                    "id": scalp_log_id,
                    "Time": data['sim_time'],
                    "Index": idx_name,
                    "Signal": f"⚡ {data['scalp_dir']} ({data['scalp_reason']})",
                    "Spot": data['spot'],
                    "T1": data['scalp_t'],
                    "SL": data['scalp_sl'],
                    "Smart Money": data['sm_status']
                })
        
        if data["signal"] != "NEUTRAL":
            if both_aligned:
                st.markdown("🔥 **HIGH CONVICTION: Nifty और Sensex दोनों एक ही दिशा में!**")
            if data["is_choppy_time"]:
                st.caption("⚠️ **Time-Filter Warning:** कम लिक्विडिटी / शुरुआती उथल-पुथल का समय — छोटी क्वांटिटी से ट्रेड करें।")
            
            log_id = f"{idx_name}_{data['sim_time']}_{data['signal']}"
            if not any(x['id'] == log_id for x in st.session_state.signal_logs):
                st.session_state.signal_logs.insert(0, {
                    "id": log_id,
                    "Time": data['sim_time'],
                    "Index": idx_name,
                    "Signal": f"GAMMA {data['signal']}" if data['gamma_blast'] else data['signal'],
                    "Spot": data['spot'],
                    "T1": data['t1'],
                    "SL": data['sl'],
                    "Smart Money": data['sm_status']
                })
                
        if data["gamma_blast"]:
            st.error(f"🚀 **GAMMA BLAST ({data['signal']})!** | T1: `{data['t1']}` | T2: `{data['t2']}` | SL: `{data['sl']}` (Trail 9EMA: `{data['ema9']}`)")
            trigger_sound = True
        elif data["signal"] == "BULLISH":
            st.success(f"🟢 **BULLISH BREAKOUT** | Buy `{data['atm_strike']} CE` @ `₹{data['atm_ce']['ltp']}` | T1: `{data['t1']}` | T2: `{data['t2']}` | SL: `{data['sl']}` (Trail 9EMA: `{data['ema9']}`)")
            trigger_sound = True
        elif data["signal"] == "BEARISH":
            st.warning(f"🔴 **BEARISH BREAKDOWN** | Buy `{data['atm_strike']} PE` @ `₹{data['atm_pe']['ltp']}` | T1: `{data['t1']}` | T2: `{data['t2']}` | SL: `{data['sl']}` (Trail 9EMA: `{data['ema9']}`)")
            trigger_sound = True
        else:
            st.info(f"⏳ **NEUTRAL / CONSOLIDATING** — {data.get('wait_msg', 'ब्रेकआउट की प्रतीक्षा करें')} (Bull: `{data['bull_pts']}/7`, Bear: `{data['bear_pts']}/7`)")
         

if st.session_state.signal_logs:
    st.divider()
    col_log_h, col_log_btn = st.columns([4, 1])
    col_log_h.subheader("📜 आज के जनरेट हुए सिग्नल्स (Live Signal Log)")
    if col_log_btn.button("🗑️ लॉग साफ़ करें"):
        st.session_state.signal_logs = []
        st.rerun()
    log_df = pd.DataFrame(st.session_state.signal_logs).drop(columns=['id'])
    st.dataframe(log_df, use_container_width=True, hide_index=True)

if trigger_sound and sound_alert:
    play_beep()
if auto_refresh:
    time.sleep(refresh_sec)
    st.rerun()
    
