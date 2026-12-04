import streamlit as st
import pandas as pd
import requests
import plotly.graph_objects as go
from datetime import datetime
import datetime as dt
from streamlit_autorefresh import st_autorefresh

st.set_page_config(layout="wide", page_title="WHALE + STOCKS FULL")
st.title("🐋 WHALE + 📈 STOCKS - FULL CODE (Koi Feature Kam Nahi)")

st_autorefresh(interval=60*1000, key="full_final")

TOKEN = st.sidebar.text_input("Upstox Token", type="password").strip()
if not TOKEN:
    st.warning("Pehle Token daal sidebar me")
    st.stop()

headers = {'Authorization': f'Bearer {TOKEN}'}

# ============ COMMON ============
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

def get_max_pain(spot):
    try:
        if spot is None: return None
        # Asli Max Pain - Option Chain se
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
            best_strike, best_loss = None, float('inf')
            for test_strike, _, _ in rows:
                total_loss = 0
                for strike, ce_oi, pe_oi in rows:
                    if test_strike < strike: total_loss += (strike - test_strike) * ce_oi
                    if test_strike > strike: total_loss += (test_strike - strike) * pe_oi
                if total_loss < best_loss:
                    best_loss, best_strike = total_loss, test_strike
            return best_strike
        return round(spot/100)*100
    except:
        return round(spot/100)*100 if spot else None

def get_flexible_wall(df, spot):
    if df is None or len(df)==0 or spot is None: return spot, spot, "WAIT", spot
    recent = df.tail(20)
    lows = sorted([x for x in recent['low'].tolist() if x <= spot+30], reverse=True)
    highs = sorted([x for x in recent['high'].tolist() if x >= spot-30])
    support = next((l for l in lows if l <= spot), round((spot-50)/50)*50)
    resistance = next((h for h in highs if h >= spot), round((spot+50)/50)*50)
    if abs(spot-support) <= abs(spot-resistance):
        return support, resistance, "SUPPORT", support
    else:
        return support, resistance, "RESISTANCE", resistance

# History ke liye
if 'history' not in st.session_state:
    st.session_state.history = []
if 'last_trap' not in st.session_state:
    st.session_state.last_trap = "⚪ WAIT - Beech me hai"
    st.session_state.trap_count = 0
    st.session_state.target = 0

def add_history(signal, price):
    now = dt.datetime.now().strftime("%d-%b %H:%M:%S")
    # Ek hi signal baar-baar na aaye
    if len(st.session_state.history)==0 or st.session_state.history[-1]['Signal'] != signal:
        st.session_state.history.append({"Time": now, "Signal": signal, "Price": price})

tab1, tab2 = st.tabs(["🐋 WHALE TRAP", "📈 TOP 50 STOCKS"])

# ================= TAB 1 : WHALE =================
with tab1:
    MAP = {"Nifty 50":"NSE_INDEX|Nifty 50","Nifty Bank":"NSE_INDEX|Nifty Bank","SENSEX":"BSE_INDEX|SENSEX","BANKEX":"BSE_INDEX|BANKEX","CRUDEOIL":"MCX_FO|573422"}
    sel = st.selectbox("Index Chuno", list(MAP.keys()))
    INST = MAP[sel]
    df = get_candles(INST)
    ltp = get_ltp(INST)

    if df is None:
        st.error("Data nahi aaya, Token expire?")
    else:
        last = df.iloc[-1]
        body = abs(last['close']-last['open'])
        wick_up = last['high']-max(last['open'],last['close'])
        wick_down = min(last['open'],last['close'])-last['low']
        new_signal = None
        entry = target = 0
        BUFFER = 2.0
        if wick_up > body*0.8 and body > 0.5:
            entry = last['high']+BUFFER; target = entry-1.5
            new_signal = f"🔴 PERFECT SELL TRAP @ {entry:.1f}"
        elif wick_down > body*0.8 and body > 0.5:
            entry = last['low']-BUFFER; target = entry+1.5
            new_signal = f"🟢 PERFECT BUY TRAP @ {entry:.1f}"

        if new_signal:
            st.session_state.last_trap = new_signal
            st.session_state.target = target
            st.session_state.trap_count = 0
            add_history(new_signal, round(ltp if ltp else last['close'],1))
        else:
            st.session_state.trap_count += 1

        final = st.session_state.last_trap
        if "TRAP" in final:
            if st.session_state.trap_count == 0:
                final += f" | TARGET: {st.session_state.target:.1f} (1.5 pt kaat le)"
            else:
                final += f" (Hold {st.session_state.trap_count} candle pehle) | TARGET: {st.session_state.target:.1f}"

        st.info(f"⏰ Last Update: {datetime.now().strftime('%H:%M:%S')} | Auto refresh: 60 sec")
        if "SELL" in final: st.error(f"## {final}")
        elif "BUY" in final: st.success(f"## {final}")
        else: st.info(f"## {final}")

        disp = ltp if ltp else last['close']
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("LTP", f"{disp:.1f}")
        c2.metric("Body", f"{body:.1f}")
        c3.metric("Range", f"{(last['high']-last['low']):.1f}")
        c4.metric("Candles", f"{len(df)}")

        support, resistance, wall_type, wall = get_flexible_wall(df, disp)
        max_pain = get_max_pain(disp)
        c5,c6,c7 = st.columns(3)
        c5.metric("🧱 Flexible Wall", f"{wall:.1f} ({wall_type})")
        c6.metric("🟢 Support", f"{support:.1f} | 🔴 Resist {resistance:.1f}")
        if max_pain:
            c7.metric("🎯 Max Pain", f"{max_pain:.1f}", delta=f"{disp-max_pain:+.1f} Spot se doori")
            if abs(disp-max_pain) <= 30:
                st.warning(f"🎯 Market Max Pain {max_pain:.1f} ke paas hai - Blast ka chance kam hai")
            elif disp > max_pain: st.info(f"📈 Spot Max Pain se upar hai - Put wale dabav me hai")
            else: st.info(f"📉 Spot Max Pain se neeche hai - Call wale dabav me hai")

        fig = go.Figure(data=[go.Candlestick(x=df['time'], open=df['open'], high=df['high'], low=df['low'], close=df['close'])])
        fig.add_hline(y=wall, line_dash="dash", line_color="yellow", annotation_text=f"Wall {wall:.1f}")
        fig.add_hline(y=support, line_dash="dot", line_color="green", annotation_text=f"Support {support:.1f}")
        fig.add_hline(y=resistance, line_dash="dot", line_color="red", annotation_text=f"Resist {resistance:.1f}")
        if max_pain: fig.add_hline(y=max_pain, line_dash="solid", line_color="orange", annotation_text=f"Max Pain {max_pain:.1f}")
        fig.update_layout(template="plotly_dark", xaxis_rangeslider_visible=False, height=500)
        st.plotly_chart(fig, use_container_width=True)

        st.markdown("### 📜 Aaj ki Signal History")
        if len(st.session_state.history)>0: st.table(st.session_state.history)
        else: st.write("Abhi tak koi Signal nahi bana")

# ================= TAB 2 : STOCKS =================
with tab2:
    st.subheader("📈 Nifty 50 - Top 5 Upar / Neeche + Gap + Breakout + VWAP")
    STOCKS = {
        "RELIANCE":"NSE_EQ|INE002A01018","TCS":"NSE_EQ|INE467B01029","INFY":"NSE_EQ|INE009A01021","HDFCBANK":"NSE_EQ|INE040A01034","ICICIBANK":"NSE_EQ|INE090A01021",
        "SBIN":"NSE_EQ|INE062A01020","TATAMOTORS":"NSE_EQ|INE155A01022","TATASTEEL":"NSE_EQ|INE081A01020","ADANIENT":"NSE_EQ|INE423A01024","ITC":"NSE_EQ|INE154A01025",
        "LT":"NSE_EQ|INE018A01030","TITAN":"NSE_EQ|INE280A01028","AXISBANK":"NSE_EQ|INE238A01034","KOTAKBANK":"NSE_EQ|INE237A01028","BAJFINANCE":"NSE_EQ|INE296A01024",
        "MARUTI":"NSE_EQ|INE585B01010","SUNPHARMA":"NSE_EQ|INE044A01036","ONGC":"NSE_EQ|INE213A01029","NTPC":"NSE_EQ|INE733E01010","POWERGRID":"NSE_EQ|INE752E01010",
        "ULTRACEMCO":"NSE_EQ|INE481G01011","JSWSTEEL":"NSE_EQ|INE019A01038","HINDALCO":"NSE_EQ|INE038A01020","COALINDIA":"NSE_EQ|INE522F01014","BPCL":"NSE_EQ|INE029A01011",
        "TATACONSUM":"NSE_EQ|INE192A01025","GRASIM":"NSE_EQ|INE047A01021","TECHM":"NSE_EQ|INE669C01036","WIPRO":"NSE_EQ|INE075A01022","HCLTECH":"NSE_EQ|INE860A01027",
        "BHARTIARTL":"NSE_EQ|INE397D01024","ASIANPAINT":"NSE_EQ|INE021A01026","NESTLEIND":"NSE_EQ|INE239A01016","HINDUNILVR":"NSE_EQ|INE030A01027","BRITANNIA":"NSE_EQ|INE216A01030",
        "EICHERMOT":"NSE_EQ|INE066A01021","HEROMOTOCO":"NSE_EQ|INE158A01026","BAJAJ-AUTO":"NSE_EQ|INE028A01039","M&M":"NSE_EQ|INE101A01026","ADANIPORTS":"NSE_EQ|INE742F01042",
        "CIPLA":"NSE_EQ|INE059A01026","DRREDDY":"NSE_EQ|INE089A01023","DIVISLAB":"NSE_EQ|INE361A01024","APOLLOHOSP":"NSE_EQ|INE437A01024","TATAPOWER":"NSE_EQ|INE245A01021",
        "HDFCLIFE":"NSE_EQ|INE795G01014","SBILIFE":"NSE_EQ|INE123W01011","INDUSINDBK":"NSE_EQ|INE095A01012","BAJAJFINSV":"NSE_EQ|INE918I01026","SHRIRAMFIN":"NSE_EQ|INE721A01047",
    }
    rows = []
    for name, key in STOCKS.items():
        cdf = get_candles(key)
        if cdf is not None and len(cdf)>5:
            o = cdf.iloc[0]['open']; c = cdf.iloc[-1]['close']; h = cdf['high'].max(); l = cdf['low'].min()
            chg = (c-o)/o*100
            # Gap = Aaj ka Open vs Kal ka Close (approx - pehli candle ke pehle se) -> yahan Open vs Day Low/High se Gap
            gap = (o - cdf.iloc[1]['close'])/cdf.iloc[1]['close']*100 if len(cdf)>1 else 0
            vwap = (cdf['close']*cdf['volume']).sum()/cdf['volume'].sum() if cdf['volume'].sum()>0 else c
            # Breakout = LTP ne Day High tod diya
            breakout = "🚀 BREAKOUT" if c >= h*0.999 else ("📉 BREAKDOWN" if c <= l*1.001 else "➖ Range me")
            rows.append({"Stock":name,"LTP":round(c,1),"Open":round(o,1),"Change %":round(chg,2),"Gap %":round(gap,2),"VWAP":round(vwap,1),"VWAP Signal":"🟢 Upar" if c>vwap else "🔴 Neeche","Breakout":breakout})
    if rows:
        sdf = pd.DataFrame(rows).sort_values("Change %", ascending=False)
        c1,c2 = st.columns(2)
        with c1:
            st.success("🚀 TOP 5 UPAR")
            st.dataframe(sdf.head(5), use_container_width=True, hide_index=True)
        with c2:
            st.error("📉 TOP 5 NEECHE")
            st.dataframe(sdf.tail(5).sort_values("Change %"), use_container_width=True, hide_index=True)
        st.markdown("### 📋 Puri 50 List - Gap + Breakout + VWAP")
        st.dataframe(sdf, use_container_width=True, height=650)
    else:
        st.warning("Stocks ka Data nahi aaya - Thodi der baad Refresh kar")
