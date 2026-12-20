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
IST = pytz.timezone('Asia/Kolkata')
UPSTOX_API = "https://api.upstox.com/v2"
UPSTOX_ASSETS = "https://assets.upstox.com"
AUDIO_SRC = "https://actions.google.com"
@st.cache_resource
def get_http_session():
    return requests.Session()

SESSION = get_http_session()

@st.cache_data(ttl=43200)
def get_next_expiry(weekday):
    today = datetime.now(IST).date()
    days_ahead = (weekday - today.weekday() + 7) % 7
    if days_ahead == 0:
        return today
    return today + timedelta(days=days_ahead)

def fetch_upstox_instruments():
    nifty_exp = get_next_expiry(1)   # Nifty = Tuesday
    sensex_exp = get_next_expiry(3)  # Sensex = Thursday
    defaults = {
        "NIFTY": {"fut_key": "NSE_FO|43210", "expiry": nifty_exp.strftime("%Y-%m-%d")},
        "SENSEX": {"fut_key": "BSE_FO|83210", "expiry": sensex_exp.strftime("%Y-%m-%d")}
    }
    return defaults
def fetch_upstox_instruments():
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
with st.sidebar:
    st.header("⚡ अल्ट्रा-फास्ट स्कैनर सेटिंग्स")
    access_token = st.text_input("🔑 Upstox Access Token डालें", type="password")
    auto_refresh = st.toggle("🔄 लाइव ऑटो-रिफ्रेश चालू रखें", value=True)
    refresh_sec = st.slider("⏱️ रिफ्रेश स्पीड (सेकंड में)", min_value=1, max_value=15, value=2, help="1 या 2 सेकंड सबसे तेज़ लाइव अपडेट के लिए")
    sound_alert = st.toggle("🔔 ब्रेकआउट साउंड अलर्ट", value=True)
    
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

if 'oi_history' not in st.session_state:
    st.session_state.oi_history = {}

def play_beep():
    st.components.v1.html(f'<audio autoplay><source src="{AUDIO_SRC}" type="audio/ogg"></audio>', height=0)
# --- SMART MONEY + VOLUME ---
def smart_money(price, prev_price, oi, prev_oi):
    if price > prev_price and oi > prev_oi:
        return "🟢 Smart IN"
    elif price < prev_price and oi > prev_oi:
        return "🔴 Smart OUT"
    elif price > prev_price and oi < prev_oi:
        return "🟡 Covering"
    else:
        return "⚪ Bhag rahe"
def volume_signal(volume, avg_volume):
    if volume > 2 * avg_volume:
        return "🔥 Vol 2x"
    else:
        return ""

@st.cache_data(ttl=3600)
@st.cache_data(ttl=3600)
def get_previous_day_hl(instrument_key, token):
    encoded_key = requests.utils.quote(instrument_key, safe='')
    to_date = datetime.now(IST).strftime("%Y-%m-%d")
    from_date = (datetime.now(IST) - timedelta(days=10)).strftime("%Y-%m-%d")
    url = f"{UPSTOX_API}/historical-candle/{encoded_key}/day/{to_date}/{from_date}"
    headers = {'Accept': 'application/json', 'Authorization': f'Bearer {token.strip()}'}
    try:
        res = SESSION.get(url, headers=headers, timeout=5).json()
        if res.get('status') == 'success' and res.get('data', {}).get('candles'):
            today_str = datetime.now(IST).strftime("%Y-%m-%d")
            for c in res['data']['candles']:
                if not c[0].startswith(today_str):
                    return round(c[2], 2), round(c[3], 2)
    except Exception:
        pass
    return None, None

@st.cache_data(ttl=14400)
def get_cached_past_1m_candles(instrument_key, token):
    """पिछले 4 दिनों की 1-मिनट कैंडल्स को कैश करता है ताकि हर सेकंड डाउनलोड न करनी पड़ें"""
    encoded_key = requests.utils.quote(instrument_key, safe='')
    to_date = datetime.now(IST).strftime("%Y-%m-%d")
    from_date = (datetime.now(IST) - timedelta(days=4)).strftime("%Y-%m-%d")
    hist_url = f"{UPSTOX_API}/historical-candle/{encoded_key}/1minute/{to_date}/{from_date}"
    headers = {'Accept': 'application/json', 'Authorization': f'Bearer {token.strip()}'}
    try:
        h_res = SESSION.get(hist_url, headers=headers, timeout=6).json()
        if h_res.get('status') == 'success' and h_res.get('data', {}).get('candles'):
            return h_res['data']['candles']
    except Exception:
        pass
    return []

def get_market_and_sectors_data():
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
        df_stocks = pd.DataFrame(stocks_list)
        if not df_stocks.empty:
            df_stocks = df_stocks.sort_values(by="Change %", ascending=False).reset_index(drop=True)
        return df_stocks, adv, dec, hw_green, sectors_data, None
    else:
        err_msg = res.get('errors', [{}])[0].get('message', 'टोकन अमान्य या एक्सपायर हो गया है')
        return pd.DataFrame(), 0, 0, 0, {}, err_msg

def get_5m_candles(instrument_key, token, is_futures=False):
    encoded_key = requests.utils.quote(instrument_key, safe='')
    intra_url = f"{UPSTOX_API}/historical-candle/intraday/{encoded_key}/1minute"
    
    candles = list(get_cached_past_1m_candles(instrument_key, token))
    try:
        i_res = SESSION.get(intra_url, headers=HEADERS, timeout=4).json()
        if i_res.get('status') == 'success' and i_res.get('data', {}).get('candles'):
            candles.extend(i_res['data']['candles'])
    except Exception:
        pass

    if not candles:
        return pd.DataFrame()

    df = pd.DataFrame(candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume', 'oi'])
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df = df.drop_duplicates(subset=['timestamp']).sort_values('timestamp').reset_index(drop=True).set_index('timestamp')
    df_5m = df.resample('5min').agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'volume': 'sum', 'oi': 'last'}).dropna()
    if df_5m.empty:
        return df_5m

    if is_futures:
        today_date = datetime.now(IST).date()
        is_today = (df_5m.index.date == today_date)
        tp = (df_5m['high'] + df_5m['low'] + df_5m['close']) / 3
        today_tp_vol = (tp * df_5m['volume']).where(is_today, 0)
        today_vol = df_5m['volume'].where(is_today, 0)
        cum_vol = today_vol.cumsum()
        df_5m['VWAP'] = np.where(cum_vol > 0, today_tp_vol.cumsum() / cum_vol, df_5m['close'])

    delta = df_5m['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    df_5m['RSI'] = 100 - (100 / (1 + (gain / loss)))
    df_5m['EMA9'] = df_5m['close'].ewm(span=9, adjust=False).mean()
    df_5m['EMA20'] = df_5m['close'].ewm(span=20, adjust=False).mean()

    tr = pd.concat([df_5m['high'] - df_5m['low'], np.abs(df_5m['high'] - df_5m['close'].shift()), np.abs(df_5m['low'] - df_5m['close'].shift())], axis=1).max(axis=1)
    up_move, down_move = df_5m['high'] - df_5m['high'].shift(), df_5m['low'].shift() - df_5m['low']
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    tr_smooth = tr.rolling(window=14).sum()
    plus_di = 100 * (pd.Series(plus_dm, index=df_5m.index).rolling(window=14).sum() / tr_smooth)
    minus_di = 100 * (pd.Series(minus_dm, index=df_5m.index).rolling(window=14).sum() / tr_smooth)
    df_5m['ADX'] = ((np.abs(plus_di - minus_di) / (plus_di + minus_di)) * 100).rolling(window=14).mean()
    return df_5m
def analyze_index(name, cfg, adv, dec, hw_green, token):
    spot_df = get_5m_candles(cfg['spot_key'], token, is_futures=False)
    fut_df = get_5m_candles(cfg['fut_key'], token, is_futures=True)
    pdh, pdl = get_previous_day_hl(cfg['spot_key'], token)
    if len(spot_df) < 10 or len(fut_df) < 10:
        return {"status": "waiting", "msg": "कैंडल डेटा लोड हो रहा है..."}

    closed_candle, closed_fut = spot_df.iloc[-2], fut_df.iloc[-2]
    today_df = spot_df[spot_df.index.date == datetime.now(IST).date()]
    day_high = round(today_df['high'].max(), 2) if not today_df.empty else round(spot_df['high'].iloc[-1], 2)
    day_low = round(today_df['low'].min(), 2) if not today_df.empty else round(spot_df['low'].iloc[-1], 2)
    orb_df = today_df.between_time('09:15', '09:29') if not today_df.empty else pd.DataFrame()
    orb_high = round(orb_df['high'].max(), 2) if not orb_df.empty else day_high
    orb_low = round(orb_df['low'].min(), 2) if not orb_df.empty else day_low
    
    window = spot_df.iloc[-8:-2]
    r_high, r_low = window['high'].max(), window['low'].min()
    r_size = round(r_high - r_low, 1)
    
    avg_vol = fut_df['volume'].iloc[-8:-2].mean()
    vol_ratio = round(closed_fut['volume'] / avg_vol, 1) if avg_vol > 0 else 0
    vol_spike = vol_ratio >= 1.5
    
    above_vwap = closed_fut['close'] > closed_fut['VWAP']
    below_vwap = closed_fut['close'] < closed_fut['VWAP']
    ema_bull = closed_candle['close'] > closed_candle['EMA9'] > closed_candle['EMA20']
    ema_bear = closed_candle['close'] < closed_candle['EMA9'] < closed_candle['EMA20']
    
    step = cfg['strike_step']
    res_strike, sup_strike = round(r_high / step) * step, round(r_low / step) * step
    atm_strike = round(closed_candle['close'] / step) * step
    
    oc_url = f"{UPSTOX_API}/option/chain"
    ce_diff = pe_diff = ce_gamma = pe_gamma = 0
    total_ce_oi = total_pe_oi = total_ce_chg_oi = total_pe_chg_oi = 0
    total_ce_vol = total_pe_vol = 0
    max_ce_oi = max_ce_strike = max_pe_oi = max_pe_strike = 0
    atm_ce_info = {"ltp": 0, "delta": 0, "iv": 0, "vol": 0}
    atm_pe_info = {"ltp": 0, "delta": 0, "iv": 0, "vol": 0}
    
    try:
        oc_res = SESSION.get(oc_url, headers=HEADERS, params={'instrument_key': cfg['spot_key'], 'expiry_date': cfg['expiry']}, timeout=4).json()
        if oc_res.get('status') == 'success':
            for item in oc_res.get('data', []):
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
    pcr = round(total_pe_oi / total_ce_oi, 2) if total_ce_oi > 0 else 0
    chg_pcr = round(total_pe_chg_oi / total_ce_chg_oi, 2) if total_ce_chg_oi > 0 else 0
    vol_pcr = round(total_pe_vol / total_ce_vol, 2) if total_ce_vol > 0 else 0
    
    now_ist = datetime.now(IST)
    curr_time = now_ist.time()
    is_expiry = (now_ist.strftime("%Y-%m-%d") == cfg['expiry'])
    is_after_1pm = (curr_time >= datetime.strptime("13:00", "%H:%M").time())
    
    # टाइम-फ़िल्टर चेक (9:15-9:25 शुरुआती उथल-पुथल और 12:00-1:15 लंच/कम लिक्विडिटी)
    is_choppy_time = (
        (datetime.strptime("09:15", "%H:%M").time() <= curr_time <= datetime.strptime("09:25", "%H:%M").time()) or
        (datetime.strptime("12:00", "%H:%M").time() <= curr_time <= datetime.strptime("13:15", "%H:%M").time())
    )
    
    adx_val = round(closed_candle['ADX'], 1) if not pd.isna(closed_candle['ADX']) else 0
    ema9_val = round(closed_candle['EMA9'], 1) if not pd.isna(closed_candle['EMA9']) else round((r_high + r_low) / 2, 1)
    spot_close = round(closed_candle['close'], 2)
    
    signal, gamma_blast = "NEUTRAL", False
    t1 = t2 = 0
    
    # सिग्नल लॉजिक (पुरानी 6 शर्तें + नया ADX >= 20 और 9/20 EMA फ़िल्टर)
    if r_size <= cfg['max_range'] and adx_val >= 20:
        if closed_candle['close'] > r_high and closed_candle['RSI'] > 60 and vol_spike and above_vwap and ema_bull and adv >= 30 and hw_green >= 3:
            signal = "BULLISH"
            t1 = round(spot_close + (r_size * 1.5), 1)
            t2 = round(spot_close + (r_size * 2.5), 1)
            if is_expiry and is_after_1pm and ce_gamma >= cfg['gamma_threshold'] and ce_diff < 0:
                gamma_blast = True
        elif closed_candle['close'] < r_low and closed_candle['RSI'] < 40 and vol_spike and below_vwap and ema_bear and dec >= 30 and hw_green <= 1:
            signal = "BEARISH"
            t1 = round(spot_close - (r_size * 1.5), 1)
            t2 = round(spot_close - (r_size * 2.5), 1)
            if is_expiry and is_after_1pm and pe_gamma >= cfg['gamma_threshold'] and pe_diff < 0:
                gamma_blast = True

    return {
        "status": "ok", "spot": spot_close, "day_high": day_high, "day_low": day_low,
        "pdh": pdh, "pdl": pdl, "orb_high": orb_high, "orb_low": orb_low, "r_high": round(r_high, 2), "r_low": round(r_low, 2), "r_size": r_size,
        "rsi": round(closed_candle['RSI'], 1) if not pd.isna(closed_candle['RSI']) else 0,
        "adx": adx_val, "ema9": ema9_val,
        "ema_bull": ema_bull, "ema_bear": ema_bear, "above_vwap": above_vwap,
        "vol_spike": vol_spike, "vol_ratio": vol_ratio,
        "pcr": pcr, "chg_pcr": chg_pcr, "vol_pcr": vol_pcr,
        "ce_vol_cr": round(total_ce_vol / 10000000, 2), "pe_vol_cr": round(total_pe_vol / 10000000, 2),
        "max_ce_strike": max_ce_strike, "max_pe_strike": max_pe_strike, "atm_strike": atm_strike,
        "atm_ce": atm_ce_info, "atm_pe": atm_pe_info, "res_strike": res_strike, "sup_strike": sup_strike,
        "ce_diff": ce_diff, "pe_diff": pe_diff, "ce_gamma": ce_gamma, "pe_gamma": pe_gamma,
        "signal": signal, "gamma_blast": gamma_blast, "is_choppy_time": is_choppy_time,
        "sl": round((r_high + r_low) / 2, 1), "t1": t1, "t2": t2
    }

st.title("⚡ Nifty & Sensex Pro Intraday + Gamma Blast Scanner")
st.caption(f"अंतिम अपडेट: {datetime.now(IST).strftime('%d-%b-%Y %H:%M:%S')} IST | रिफ्रेश रेट: {refresh_sec}s")

if not access_token:
    st.warning("👈 शुरू करने के लिए कृपया बाईं तरफ (Sidebar) अपना **Upstox Access Token** पेस्ट करें।")
    st.stop()

df_stocks, adv, dec, hw_green, sectors_data, stock_err = get_market_and_sectors_data()
if stock_err:
    st.error(f"⚠️ डेटा लोड करने में समस्या: {stock_err}")
    st.stop()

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
        st.dataframe(df_stocks, use_container_width=True, height=380, hide_index=True)

# दोनों इंडेक्स का डेटा पहले निकाल लें ताकि आपसी तालमेल (High Conviction) चेक हो सके
nifty_data = analyze_index("NIFTY", CONFIG["NIFTY"], adv, dec, hw_green, access_token)
sensex_data = analyze_index("SENSEX", CONFIG["SENSEX"], adv, dec, hw_green, access_token)

both_aligned = (
    nifty_data.get("status") == "ok" and sensex_data.get("status") == "ok" and
    nifty_data["signal"] != "NEUTRAL" and nifty_data["signal"] == sensex_data["signal"]
)

col_nifty, col_sensex = st.columns(2)
trigger_sound = False

for idx_name, data, col in [("NIFTY", nifty_data, col_nifty), ("SENSEX", sensex_data, col_sensex)]:
    with col:
        st.subheader(f"🎯 {idx_name} लाइव एनालिसिस (Exp: {CONFIG[idx_name]['expiry']})")
        if data["status"] == "waiting":
            st.info(data["msg"])
            continue
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Spot (5m)", f"₹{data['spot']}")
        m2.metric("30m Range", f"{data['r_size']} pts", delta=f"Max: {CONFIG[idx_name]['max_range']}", delta_color="off")
        m3.metric("RSI (14)", data["rsi"])
        m4.metric("ADX Strength", data["adx"], delta="Strong" if data["adx"] >= 20 else "Weak", delta_color="normal" if data["adx"] >= 20 else "off")
        
        st.markdown(f"**📍 Key Levels:** Day H/L: `{data['day_high']}` / `{data['day_low']}` | ORB (15m): `{data['orb_high']}` / `{data['orb_low']}` | Prev Day H/L: `{data['pdh']}` / `{data['pdl']}`")
        ema_txt = "🟢 Bullish (9>20)" if data['ema_bull'] else ("🔴 Bearish (9<20)" if data['ema_bear'] else "⚪ Sideways")
        st.markdown(f"**📊 Trend & Vol:** 30m रेंज `{data['r_low']}-{data['r_high']}` | VWAP: {'🟢 ऊपर' if data['above_vwap'] else '🔴 नीचे'} | EMA: {ema_txt} | Fut Vol: **{'✅' if data['vol_spike'] else '⚪'} {data['vol_ratio']}x**")
        
        pcr_status = "🟢 Bullish" if data['pcr'] >= 1.1 else ("🔴 Bearish" if data['pcr'] <= 0.8 else "⚪ Neutral")
        st.markdown(f"**⛓️ Option Chain:** Total PCR `{data['pcr']}` ({pcr_status}) | Intraday Chg PCR: `{data['chg_pcr']}` | Vol PCR: `{data['vol_pcr']}` (PE `{data['pe_vol_cr']}Cr` vs CE `{data['ce_vol_cr']}Cr`)")
        st.markdown(f"**🧱 OI Walls:** Max Call Res: `{data['max_ce_strike']} CE` | Max Put Sup: `{data['max_pe_strike']} PE`")
        st.markdown(f"**🎯 ATM ({data['atm_strike']}):** CE `₹{data['atm_ce']['ltp']}` (Δ {data['atm_ce']['delta']}, IV {data['atm_ce']['iv']}%, Vol {data['atm_ce']['vol']}L) | PE `₹{data['atm_pe']['ltp']}` (Δ {data['atm_pe']['delta']}, IV {data['atm_pe']['iv']}%, Vol {data['atm_pe']['vol']}L)  \n**⚡ Breakout OI/Gamma:** Res `{data['res_strike']} CE` (OI `{data['ce_diff']:+}`, Γ `{data['ce_gamma']}`) | Sup `{data['sup_strike']} PE` (OI `{data['pe_diff']:+}`, Γ `{data['pe_gamma']}`)")
        st.divider()
        
        if data["signal"] != "NEUTRAL":
            if both_aligned:
                st.markdown("🔥 **HIGH CONVICTION: Nifty और Sensex दोनों एक ही दिशा में!**")
            if data["is_choppy_time"]:
                st.caption("⚠️ **Time-Filter Warning:** कम लिक्विडिटी / शुरुआती उथल-पुथल का समय — छोटी क्वांटिटी से ट्रेड करें।")
                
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
            st.info("⏳ **NEUTRAL / CONSOLIDATING** — सभी शर्तों (ADX ≥ 20 + EMA + Range) के पूरा होने की प्रतीक्षा करें")

if trigger_sound and sound_alert:
    play_beep()
if auto_refresh:
    time.sleep(refresh_sec)
    st.rerun()
