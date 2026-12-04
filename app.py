import streamlit as st
import pandas as pd
import requests
import plotly.graph_objects as go
from datetime import datetime
import datetime as dt
from streamlit_autorefresh import st_autorefresh

st.set_page_config(layout="wide", page_title="WHALE + STOCKS - FINAL")
st.title("🐋 WHALE + 📈 STOCKS - EK DASHBOARD")

st_autorefresh(interval=60*1000, key="final_one")

TOKEN = st.sidebar.text_input("Upstox Token", type="password").strip()
if not TOKEN:
    st.warning("Pehle Token daal sidebar me")
    st.stop()

headers = {'Authorization': f'Bearer {TOKEN}'}

# ============ COMMON FUNCTIONS ============
def get_candles(instrument):
    try:
        r = requests.get(f"https://api.upstox.com/v2/historical-candle/intraday/{instrument}/1minute", headers=headers, timeout=10)
        data = r.json()
        df = pd.DataFrame(data['data']['candles'], columns=['time','open','high','low','close','volume','oi'])
        df['time'] = pd.to_datetime(df['time'])
        return df.sort_values('time')
    except: return None

def get_ltp(instrument):
    try:
        r = requests.get(f"https://api.upstox.com/v2/market-quote/ltp?instrument_key={instrument}", headers=headers, timeout=5)
        return list(r.json()['data'].values())[0]['last_price']
    except: return None

# ============ 2 TAB ============
tab1, tab2 = st.tabs(["🐋 WHALE TRAP - Nifty", "📈 TOP 50 STOCKS"])

# ---------------- TAB 1 : WHALE TRAP ----------------
with tab1:
    INSTRUMENT_MAP = {"Nifty 50":"NSE_INDEX|Nifty 50","Nifty Bank":"NSE_INDEX|Nifty Bank","SENSEX":"BSE_INDEX|SENSEX","BANKEX":"BSE_INDEX|BANKEX"}
    sel = st.selectbox("Index Chuno", list(INSTRUMENT_MAP.keys()))
    INST = INSTRUMENT_MAP[sel]
    df = get_candles(INST)
    ltp = get_ltp(INST)

    if df is None:
        st.error("Data nahi aaya, Token check kar")
    else:
        last = df.iloc[-1]
        body = abs(last['close']-last['open'])
        wick_up = last['high']-max(last['open'],last['close'])
        wick_down = min(last['open'],last['close'])-last['low']
        # FIX - Signal jaldi aaye isliye 0.8 kar diya
        signal = "⚪ WAIT - Beech me hai"
        entry = target = 0
        if wick_up > body*0.8 and body > 0.5:
            entry = last['high']+2; target = entry-1.5
            signal = f"🔴 PERFECT SELL TRAP @ {entry:.1f} | TARGET: {target:.1f}"
        elif wick_down > body*0.8 and body > 0.5:
            entry = last['low']-2; target = entry+1.5
            signal = f"🟢 PERFECT BUY TRAP @ {entry:.1f} | TARGET: {target:.1f}"

        if "SELL" in signal: st.error(f"## {signal}")
        elif "BUY" in signal: st.success(f"## {signal}")
        else: st.info(f"## {signal}")

        disp = ltp if ltp else last['close']
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("LTP", f"{disp:.1f}")
        c2.metric("Body", f"{body:.1f}")
        c3.metric("Wick Up", f"{wick_up:.1f}")
        c4.metric("Wick Down", f"{wick_down:.1f}")
        st.caption(f"⏰ Last Update: {datetime.now().strftime('%H:%M:%S')} | Auto Refresh 60 Sec")

        # Wall + Max Pain (Round Number)
        recent = df.tail(20)
        support = max([x for x in recent['low'] if x <= disp], default=disp-50)
        resist = min([x for x in recent['high'] if x >= disp], default=disp+50)
        wall = support if abs(disp-support) <= abs(disp-resist) else resist
        max_pain = round(disp/100)*100
        c5,c6,c7 = st.columns(3)
        c5.metric("🧱 Wall", f"{wall:.1f}")
        c6.metric("Support / Resist", f"{support:.1f} / {resist:.1f}")
        c7.metric("🎯 Max Pain", f"{max_pain:.1f}", delta=f"{disp-max_pain:+.1f}")

        fig = go.Figure(data=[go.Candlestick(x=df['time'], open=df['open'], high=df['high'], low=df['low'], close=df['close'])])
        fig.add_hline(y=wall, line_dash="dash", line_color="yellow", annotation_text=f"Wall {wall:.1f}")
        fig.add_hline(y=max_pain, line_dash="solid", line_color="orange", annotation_text=f"Max Pain {max_pain:.1f}")
        fig.update_layout(template="plotly_dark", xaxis_rangeslider_visible=False, height=450)
        st.plotly_chart(fig, use_container_width=True)

# ---------------- TAB 2 : TOP 50 STOCKS ----------------
with tab2:
    st.subheader("📈 50 Stocks - Top 5 Upar / Neeche")
    # Top Nifty 50 Stocks - Instrument Keys
    STOCKS = {
        "RELIANCE":"NSE_EQ|INE002A01018","TCS":"NSE_EQ|INE467B01029","INFY":"NSE_EQ|INE009A01021",
        "HDFCBANK":"NSE_EQ|INE040A01034","ICICIBANK":"NSE_EQ|INE090A01021","SBIN":"NSE_EQ|INE062A01020",
        "TATAMOTORS":"NSE_EQ|INE155A01022","TATASTEEL":"NSE_EQ|INE081A01020","ADANIENT":"NSE_EQ|INE423A01024",
        "ITC":"NSE_EQ|INE154A01025","LT":"NSE_EQ|INE018A01030","TITAN":"NSE_EQ|INE280A01028",
        "AXISBANK":"NSE_EQ|INE238A01034","KOTAKBANK":"NSE_EQ|INE237A01028","BAJFINANCE":"NSE_EQ|INE296A01024",
        "MARUTI":"NSE_EQ|INE585B01010","SUNPHARMA":"NSE_EQ|INE044A01036","ONGC":"NSE_EQ|INE213A01029",
        "NTPC":"NSE_EQ|INE733E01010","POWERGRID":"NSE_EQ|INE752E01010","ULTRACEMCO":"NSE_EQ|INE481G01011",
        "JSWSTEEL":"NSE_EQ|INE019A01038","HINDALCO":"NSE_EQ|INE038A01020","COALINDIA":"NSE_EQ|INE522F01014",
        "BPCL":"NSE_EQ|INE029A01011","TATACONSUM":"NSE_EQ|INE192A01025","GRASIM":"NSE_EQ|INE047A01021",
        "TECHM":"NSE_EQ|INE669C01036","WIPRO":"NSE_EQ|INE075A01022","HCLTECH":"NSE_EQ|INE860A01027",
    }
    rows = []
    for name, key in STOCKS.items():
        cdf = get_candles(key)
        if cdf is not None and len(cdf)>0:
            o = cdf.iloc[0]['open']; c = cdf.iloc[-1]['close']
            chg = (c-o)/o*100
            vwap = (cdf['close']*cdf['volume']).sum()/cdf['volume'].sum() if cdf['volume'].sum()>0 else c
            rows.append({"Stock":name,"LTP":round(c,1),"Change %":round(chg,2),"VWAP":round(vwap,1),"Signal":"🟢 VWAP Upar" if c>vwap else "🔴 VWAP Neeche"})
    if rows:
        sdf = pd.DataFrame(rows).sort_values("Change %", ascending=False)
        c1,c2 = st.columns(2)
        with c1:
            st.success("🚀 TOP 5 UPAR")
            st.dataframe(sdf.head(5), use_container_width=True, hide_index=True)
        with c2:
            st.error("📉 TOP 5 NEECHE")
            st.dataframe(sdf.tail(5).sort_values("Change %"), use_container_width=True, hide_index=True)
        st.markdown("### 📋 Puri List")
        def col(v):
            return 'color: green' if v>0 else 'color: red'
        st.dataframe(sdf.style.applymap(col, subset=['Change %']), use_container_width=True, height=600)
    else:
        st.warning("Stocks ka Data nahi aaya - Thodi der baad Refresh kar")
