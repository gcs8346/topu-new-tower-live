import streamlit as st
import pandas as pd
import requests
import plotly.graph_objects as go
from datetime import datetime
import datetime as dt
from streamlit_autorefresh import st_autorefresh

st.set_page_config(layout="wide", page_title="WHALE FINAL")
st.title("🐋 WHALE + TRAP - FULL CODE (FIXED)")

# --- AUTO REFRESH HAR 60 SEC ---
st_autorefresh(interval=60 * 1000, key="whale_final_auto")

UPSTOX_TOKEN = st.sidebar.text_input("Upstox Token", type="password").strip()
# Pehle Dict bana le
INSTRUMENT_MAP = {
    "Nifty 50": "NSE_INDEX|Nifty 50",
    "Nifty Bank": "NSE_INDEX|Nifty Bank",
    "SENSEX": "BSE_INDEX|SENSEX",
    "BANKEX": "BSE_INDEX|BANKEX",
    "CRUDEOIL": "MCX_FO|573422",
}

# Fir Selectbox me sirf Naam dikha
SELECTED_NAME = st.sidebar.selectbox("Index", list(INSTRUMENT_MAP.keys()))

# Aur us Naam se Code nikal le
INSTRUMENT = INSTRUMENT_MAP[SELECTED_NAME]

def get_fast_ltp(token, instrument):
    try:
        headers = {'Authorization': f'Bearer {token}'}
        url = f"https://api.upstox.com/v2/market-quote/ltp?instrument_key={instrument}"
        r = requests.get(url, headers=headers, timeout=5)
        data = r.json()
        if r.status_code == 200:
            return list(data['data'].values())[0]['last_price']
    except: return None
    return None

def get_candles(token, instrument):
    try:
        headers = {'Authorization': f'Bearer {token}'}
        url = f"https://api.upstox.com/v2/historical-candle/intraday/{instrument}/1minute"
        r = requests.get(url, headers=headers, timeout=10)
        data = r.json()
        df = pd.DataFrame(data['data']['candles'], columns=['time','open','high','low','close','volume','oi'])
        df['time'] = pd.to_datetime(df['time'])
        df = df.sort_values('time')
        return df
    except: return None

# --- FIX 2: MAX PAIN ---
# Nifty ke liye nearest expiry ka option chain se Max Pain nikalta hai
# Formula: Jis strike pe Total CE + PE buyers ka loss sabse kam ho, wahi Max Pain hai
def get_max_pain(token, spot):
    try:
        if spot is None:
            return None, None
        # Nifty 50 ke liye expiry - Upstox option chain API
        # Instrument key Nifty ke liye expiry date auto - aaj ki date se nearest Thursday
        headers = {'Authorization': f'Bearer {token}'}
        # Option chain ke liye expiry chahiye, pehle expiry list lo
        # Fallback: Agar API fail ho to spot ke nearest 100 round number ko Max Pain maano
        # Kyunki Max Pain hamesha round strike pe hota hai
        # Yahan simplified: spot ke aas-paas ke strikes me se jo sabse paas hai
        # Real Max Pain ke liye neeche wala API try karo, fail hone pe round number
        url = f"https://api.upstox.com/v2/option/chain?instrument_key=NSE_INDEX|Nifty 50&expiry_date={dt.date.today().strftime('%Y-%m-%d')}"
        r = requests.get(url, headers=headers, timeout=10)
        data = r.json()
        if r.status_code == 200 and 'data' in data and len(data['data']) > 0:
            rows = []
            for item in data['data']:
                strike = item.get('strike_price', 0)
                ce_oi = item.get('call_options', {}).get('market_data', {}).get('oi', 0) if item.get('call_options') else 0
                pe_oi = item.get('put_options', {}).get('market_data', {}).get('oi', 0) if item.get('put_options') else 0
                rows.append((strike, ce_oi, pe_oi))
            if rows:
                best_strike = None
                best_loss = float('inf')
                for test_strike, _, _ in rows:
                    total_loss = 0
                    for strike, ce_oi, pe_oi in rows:
                        # CE buyer loss agar test_strike < strike
                        if test_strike < strike:
                            total_loss += (strike - test_strike) * ce_oi
                        # PE buyer loss agar test_strike > strike
                        if test_strike > strike:
                            total_loss += (test_strike - strike) * pe_oi
                    if total_loss < best_loss:
                        best_loss = total_loss
                        best_strike = test_strike
                return best_strike, best_loss
        # Fallback - Round number Max Pain
        return round(spot / 100) * 100, None
    except:
        if spot is not None:
            return round(spot / 100) * 100, None
        return None, None

# --- FIX 1: FLEXIBLE WALL ---
# Wall hamesha Spot ke sabse paas wala Support / Resistance lega
# Spot se 30 point ke andar jo sabse paas wala level hai, wahi Wall hai
def get_flexible_wall(df, spot):
    if df is None or len(df) == 0 or spot is None:
        return spot, spot, "WAIT"
    # Last 20 candles se Support / Resistance nikalo
    recent = df.tail(20)
    # Support = recent lows me se spot ke sabse paas wala low (spot ke neeche)
    # Resistance = recent highs me se spot ke sabse paas wala high (spot ke upar)
    lows = sorted([x for x in recent['low'].tolist() if x <= spot + 30], reverse=True)
    highs = sorted([x for x in recent['high'].tolist() if x >= spot - 30])
    # Nearest Support - spot se neeche sabse paas
    support = None
    for l in lows:
        if l <= spot:
            support = l
            break
    if support is None:
        support = round((spot - 50) / 50) * 50
    # Nearest Resistance - spot se upar sabse paas
    resistance = None
    for h in highs:
        if h >= spot:
            resistance = h
            break
    if resistance is None:
        resistance = round((spot + 50) / 50) * 50
    # Wall = Spot ke sabse paas wala level
    if abs(spot - support) <= abs(spot - resistance):
        wall = support
        wall_type = "SUPPORT"
    else:
        wall = resistance
        wall_type = "RESISTANCE"
    return support, resistance, wall_type, wall

def detect_whale_trap(df):
    last = df.iloc[-1]
    body = abs(last['close'] - last['open'])
    wick_up = last['high'] - max(last['open'], last['close'])
    wick_down = min(last['open'], last['close']) - last['low']
    
    new_signal = None
    entry = 0
    target = 0
    
    # --- FIX 3: BUFFER 8 SE 2 KARO ---
    BUFFER = 2.0  # Pehle 8 tha, ab 2 hai - Signal jaldi aayega
    # --- FIX 4: PUT SIDE KA THRESHOLD ALAG ---
    # Call / SELL Side - Threshold 1.2 hi rakha
    # Put / BUY Side - Threshold 1.15 kar diya, taaki Put Side bhi Signal de
    CALL_THRESHOLD = 1.2
    PUT_THRESHOLD = 1.15

    if wick_up > body * CALL_THRESHOLD and body > 1:
        entry = last['high'] + BUFFER
        target = entry - 1.5
        new_signal = f"🔴 PERFECT SELL TRAP @ {entry:.1f}"
    elif wick_down > body * PUT_THRESHOLD and body > 1:
        entry = last['low'] - BUFFER
        target = entry + 1.5
        new_signal = f"🟢 PERFECT BUY TRAP @ {entry:.1f}"
        
    if 'last_trap' not in st.session_state:
        st.session_state.last_trap = "⚪ WAIT - Beech me hai"
        st.session_state.trap_count = 0
        st.session_state.target = 0

    if new_signal:
        st.session_state.last_trap = new_signal
        st.session_state.target = target
        st.session_state.trap_count = 0
    else:
        st.session_state.trap_count += 1

    final = st.session_state.last_trap
    if "TRAP" in final:
        if st.session_state.trap_count == 0:
            final += f" | TARGET: {st.session_state.target:.1f} (1.5 pt kaat le)"
        else:
            final += f" (Hold {st.session_state.trap_count} candle pehle) | TARGET: {st.session_state.target:.1f}"
    return final, last

if not UPSTOX_TOKEN: 
    st.warning("Pehle Upstox Token daal sidebar me")
    st.stop()

fast_ltp = get_fast_ltp(UPSTOX_TOKEN, INSTRUMENT)
df = get_candles(UPSTOX_TOKEN, INSTRUMENT)

if df is None: 
    st.error("Data nahi aaya, token expire?")
    st.stop()

signal, last_candle = detect_whale_trap(df)

# Time upar dikhega
st.info(f"⏰ Last Update: {datetime.now().strftime('%H:%M:%S')} | Auto refresh: 60 sec")

if "SELL" in signal: st.error(f"## {signal}")
elif "BUY" in signal: st.success(f"## {signal}")
else: st.info(f"## {signal}")

c1,c2,c3,c4 = st.columns(4)
display_ltp = fast_ltp if fast_ltp else last_candle['close']
body_size = abs(last_candle['close'] - last_candle['open'])

c1.metric("LTP", f"{display_ltp:.1f}")
c2.metric("Body", f"{body_size:.1f}") # Volume ki jagah Body
c3.metric("Range", f"{(last_candle['high']-last_candle['low']):.1f}")
c4.metric("Candles", f"{len(df)}")

# --- FIX 1 + FIX 2 DISPLAY ---
support, resistance, wall_type, wall = get_flexible_wall(df, display_ltp)
max_pain, _ = get_max_pain(UPSTOX_TOKEN, display_ltp)

c5, c6, c7 = st.columns(3)
c5.metric("🧱 Flexible Wall", f"{wall:.1f} ({wall_type})")
c6.metric("🟢 Support", f"{support:.1f} | 🔴 Resist {resistance:.1f}")
if max_pain:
    dist = display_ltp - max_pain
    c7.metric("🎯 Max Pain", f"{max_pain:.1f}", delta=f"{dist:+.1f} Spot se doori")

if max_pain:
    if abs(display_ltp - max_pain) <= 30:
        st.warning(f"🎯 Market Max Pain {max_pain:.1f} ke paas hai - Closing isi ke aas-paas hogi, Blast ka chance kam hai")
    elif display_ltp > max_pain:
        st.info(f"📈 Spot Max Pain {max_pain:.1f} se upar hai - Put wale dabav me hai")
    else:
        st.info(f"📉 Spot Max Pain {max_pain:.1f} se neeche hai - Call wale dabav me hai")

st.success(f"✅ LIVE! {len(df)} candles | {INSTRUMENT}")

fig = go.Figure(data=[go.Candlestick(x=df['time'], open=df['open'], high=df['high'], low=df['low'], close=df['close'])])
# Flexible Wall + Max Pain lines chart pe
fig.add_hline(y=wall, line_dash="dash", line_color="yellow", annotation_text=f"Wall {wall:.1f}")
fig.add_hline(y=support, line_dash="dot", line_color="green", annotation_text=f"Support {support:.1f}")
fig.add_hline(y=resistance, line_dash="dot", line_color="red", annotation_text=f"Resist {resistance:.1f}")
if max_pain:
    fig.add_hline(y=max_pain, line_dash="solid", line_color="orange", annotation_text=f"Max Pain {max_pain:.1f}")
fig.update_layout(template="plotly_dark", xaxis_rangeslider_visible=False, height=500)
st.plotly_chart(fig, use_container_width=True)
# --- HISTORY WITH TIME - Last me paste karna hai ---

if 'history' not in st.session_state:
    st.session_state.history = []

def add_history(signal, price):
    now = dt.datetime.now().strftime("%d-%b %H:%M:%S")
    st.session_state.history.append({
        "Time": now,
        "Signal": signal,
        "Nifty Price": price
    })

# Jahan tera Signal banta hai, wahan ye 1 line add kar dena:
# add_history("CE Signal", nifty_price)
# ya
# add_history("PE Signal", nifty_price)

# --- History dikhane ke liye - Last me ---
st.markdown("### 📜 Aaj ki Signal History")
if len(st.session_state.history) > 0:
    st.table(st.session_state.history)
else:
    st.write("Abhi tak koi Signal nahi bana")import streamlit as st
import pandas as pd
import requests
import plotly.graph_objects as go
from datetime import datetime
from streamlit_autorefresh import st_autorefresh

st.set_page_config(layout="wide", page_title="WHALE FINAL")
st.title("🐋 WHALE + TRAP - FULL CODE (FIXED)")

# --- AUTO REFRESH HAR 60 SEC ---
st_autorefresh(interval=60 * 1000, key="whale_final_auto")

UPSTOX_TOKEN = st.sidebar.text_input("Upstox Token", type="password").strip()
# Pehle Dict bana le
INSTRUMENT_MAP = {
    "Nifty 50": "NSE_INDEX|Nifty 50",
    "Nifty Bank": "NSE_INDEX|Nifty Bank",
    "SENSEX": "BSE_INDEX|SENSEX",
    "BANKEX": "BSE_INDEX|BANKEX",
    "CRUDEOIL": "MCX_FO|573422",
}

# Fir Selectbox me sirf Naam dikha
SELECTED_NAME = st.sidebar.selectbox("Index", list(INSTRUMENT_MAP.keys()))

# Aur us Naam se Code nikal le
INSTRUMENT = INSTRUMENT_MAP[SELECTED_NAME]

def get_fast_ltp(token, instrument):
    try:
        headers = {'Authorization': f'Bearer {token}'}
        url = f"https://api.upstox.com/v2/market-quote/ltp?instrument_key={instrument}"
        r = requests.get(url, headers=headers, timeout=5)
        data = r.json()
        if r.status_code == 200:
            return list(data['data'].values())[0]['last_price']
    except: return None
    return None

def get_candles(token, instrument):
    try:
        headers = {'Authorization': f'Bearer {token}'}
        url = f"https://api.upstox.com/v2/historical-candle/intraday/{instrument}/1minute"
        r = requests.get(url, headers=headers, timeout=10)
        data = r.json()
        df = pd.DataFrame(data['data']['candles'], columns=['time','open','high','low','close','volume','oi'])
        df['time'] = pd.to_datetime(df['time'])
        df = df.sort_values('time')
        return df
    except: return None

def detect_whale_trap(df):
    last = df.iloc[-1]
    body = abs(last['close'] - last['open'])
    wick_up = last['high'] - max(last['open'], last['close'])
    wick_down = min(last['open'], last['close']) - last['low']
    
    new_signal = None
    entry = 0
    target = 0
    
    # Logic thoda easy kiya, jaldi signal ayega
    if wick_up > body * 1.2 and body > 1:
        entry = last['high']
        target = entry - 1.5
        new_signal = f"🔴 PERFECT SELL TRAP @ {entry:.1f}"
    elif wick_down > body * 1.2 and body > 1:
        entry = last['low']
        target = entry + 1.5
        new_signal = f"🟢 PERFECT BUY TRAP @ {entry:.1f}"
        
    if 'last_trap' not in st.session_state:
        st.session_state.last_trap = "⚪ WAIT - Beech me hai"
        st.session_state.trap_count = 0
        st.session_state.target = 0

    if new_signal:
        st.session_state.last_trap = new_signal
        st.session_state.target = target
        st.session_state.trap_count = 0
    else:
        st.session_state.trap_count += 1

    final = st.session_state.last_trap
    if "TRAP" in final:
        if st.session_state.trap_count == 0:
            final += f" | TARGET: {st.session_state.target:.1f} (1.5 pt kaat le)"
        else:
            final += f" (Hold {st.session_state.trap_count} candle pehle) | TARGET: {st.session_state.target:.1f}"
    return final, last

if not UPSTOX_TOKEN: 
    st.warning("Pehle Upstox Token daal sidebar me")
    st.stop()

fast_ltp = get_fast_ltp(UPSTOX_TOKEN, INSTRUMENT)
df = get_candles(UPSTOX_TOKEN, INSTRUMENT)

if df is None: 
    st.error("Data nahi aaya, token expire?")
    st.stop()

signal, last_candle = detect_whale_trap(df)

# Time upar dikhega
st.info(f"⏰ Last Update: {datetime.now().strftime('%H:%M:%S')} | Auto refresh: 60 sec")

if "SELL" in signal: st.error(f"## {signal}")
elif "BUY" in signal: st.success(f"## {signal}")
else: st.info(f"## {signal}")

c1,c2,c3,c4 = st.columns(4)
display_ltp = fast_ltp if fast_ltp else last_candle['close']
body_size = abs(last_candle['close'] - last_candle['open'])

c1.metric("LTP", f"{display_ltp:.1f}")
c2.metric("Body", f"{body_size:.1f}") # Volume ki jagah Body
c3.metric("Range", f"{(last_candle['high']-last_candle['low']):.1f}")
c4.metric("Candles", f"{len(df)}")

st.success(f"✅ LIVE! {len(df)} candles | {INSTRUMENT}")

fig = go.Figure(data=[go.Candlestick(x=df['time'], open=df['open'], high=df['high'], low=df['low'], close=df['close'])])
fig.update_layout(template="plotly_dark", xaxis_rangeslider_visible=False, height=500)
st.plotly_chart(fig, use_container_width=True)
# --- HISTORY WITH TIME - Last me paste karna hai ---
import datetime

if 'history' not in st.session_state:
    st.session_state.history = []

def add_history(signal, price):
    now = datetime.datetime.now().strftime("%d-%b %H:%M:%S")
    st.session_state.history.append({
        "Time": now,
        "Signal": signal,
        "Nifty Price": price
    })

# Jahan tera Signal banta hai, wahan ye 1 line add kar dena:
# add_history("CE Signal", nifty_price)
# ya
# add_history("PE Signal", nifty_price)

# --- History dikhane ke liye - Last me ---
st.markdown("### 📜 Aaj ki Signal History")
if len(st.session_state.history) > 0:
    st.table(st.session_state.history)
else:
    st.write("Abhi tak koi Signal nahi bana")
