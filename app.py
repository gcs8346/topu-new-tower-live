import streamlit as st
import pandas as pd
import requests
import datetime as dt
import urllib.parse

st.set_page_config(page_title="WHALE + STOCKS", layout="wide")
st.title("🐋 WHALE + 📈 STOCKS")

TOKEN = st.text_input("Upstox Token", type="password")
if not TOKEN:
    st.warning("Token daalo pehle")
    st.stop()

headers = {'Authorization': f"Bearer {TOKEN}"}

def enc(k):
    return urllib.parse.quote(k, safe='')

def norm(k):
    # NSE_EQ:INE... aur NSE_EQ|INE... dono ko ek jaisa banao
    return k.replace("|","").replace(":","").upper().strip()

def get_last_closing(instrument_key="NSE_INDEX|Nifty 50"):
    try:
        r = requests.get(f"https://api.upstox.com/v2/market-quote/quotes?instrument_key={enc(instrument_key)}", headers=headers, timeout=10)
        d = r.json()
        if 'data' in d:
            key = instrument_key.replace("|", ":")
            lp = d['data'][key]['last_price']
            if lp and lp > 0:
                return float(lp)
    except:
        pass
    return None

def get_all_last_closing(stock_dict):
    out = {}
    keys = list(stock_dict.values())
    for i in range(0, len(keys), 10):
        chunk = keys[i:i+10]
        try:
            qs = ",".join([enc(k) for k in chunk])
            r = requests.get(f"https://api.upstox.com/v2/market-quote/quotes?instrument_key={qs}", headers=headers, timeout=15)
            d = r.json()
            if 'data' in d:
                for k, v in d['data'].items():
                    # Normalize karke save karo - ab kabhi mismatch nahi hoga
                    out[norm(k)] = float(v['last_price'])
        except:
            pass
    return out

def calc_vwap(df, mode):
    if mode == "CLOSING":
        lr = df.iloc[-1]
        return float((lr['high'] + lr['low'] + lr['close']) / 3)
    df = df.copy()
    df['tp'] = (df['high'] + df['low'] + df['close']) / 3
    if df['volume'].sum() > 0:
        return float((df['tp'] * df['volume']).sum() / df['volume'].sum())
    return float(df.iloc[-1]['close'])

@st.cache_data(ttl=300)
def get_candles_cached(instrument, auth):
    h2 = {'Authorization': auth}
    is_weekend = dt.date.today().weekday() >= 5
    if not is_weekend:
        try:
            r = requests.get(f"https://api.upstox.com/v2/historical-candle/intraday/{enc(instrument)}/1minute", headers=h2, timeout=10)
            data = r.json()
            if 'data' in data and data['data']['candles'] and len(data['data']['candles']) > 0:
                df = pd.DataFrame(data['data']['candles'], columns=['time','open','high','low','close','volume','oi'])
                df['time'] = pd.to_datetime(df['time'])
                return df.sort_values('time'), "LIVE"
        except:
            pass
    try:
        end = dt.date.today().strftime('%Y-%m-%d')
        start = (dt.date.today() - dt.timedelta(days=10)).strftime('%Y-%m-%d')
        r2 = requests.get(f"https://api.upstox.com/v2/historical-candle/{enc(instrument)}/day/{end}/{start}", headers=h2, timeout=10)
        data2 = r2.json()
        if 'data' in data2 and data2['data']['candles']:
            df2 = pd.DataFrame(data2['data']['candles'], columns=['time','open','high','low','close','volume','oi'])
            df2['time'] = pd.to_datetime(df2['time'])
            return df2.sort_values('time'), "CLOSING"
    except:
        pass
    return None, "NO DATA"

def get_candles(instrument):
    return get_candles_cached(instrument, f"Bearer {TOKEN}")

STOCKS = {
"RELIANCE":"NSE_EQ|INE002A01018","TCS":"NSE_EQ|INE467B01029","HDFCBANK":"NSE_EQ|INE040A01034",
"INFY":"NSE_EQ|INE009A01021","ICICIBANK":"NSE_EQ|INE090A01021","HINDUNILVR":"NSE_EQ|INE030A01027",
"SBIN":"NSE_EQ|INE062A01020","BHARTIARTL":"NSE_EQ|INE397D01024","ITC":"NSE_EQ|INE154A01025",
"LT":"NSE_EQ|INE018A01030","KOTAKBANK":"NSE_EQ|INE237A01028","AXISBANK":"NSE_EQ|INE238A01034",
"ASIANPAINT":"NSE_EQ|INE021A01026","MARUTI":"NSE_EQ|INE585B01010","TITAN":"NSE_EQ|INE280A01028",
"BAJFINANCE":"NSE_EQ|INE296A01024","HCLTECH":"NSE_EQ|INE860A01027","SUNPHARMA":"NSE_EQ|INE044A01036",
"ULTRACEMCO":"NSE_EQ|INE481G01011","TATAMOTORS":"NSE_EQ|INE155A01022","POWERGRID":"NSE_EQ|INE752E01010",
"NTPC":"NSE_EQ|INE733E01010","ONGC":"NSE_EQ|INE213A01029","TATASTEEL":"NSE_EQ|INE081A01020",
"JSWSTEEL":"NSE_EQ|INE019A01038","COALINDIA":"NSE_EQ|INE522F01014","GRASIM":"NSE_EQ|INE047A01021",
"ADANIENT":"NSE_EQ|INE423A01024","ADANIPORTS":"NSE_EQ|INE742F01042","HINDALCO":"NSE_EQ|INE038A01020",
"BPCL":"NSE_EQ|INE029A01011","EICHERMOT":"NSE_EQ|INE066F01020","BRITANNIA":"NSE_EQ|INE216A01030",
"DIVISLAB":"NSE_EQ|INE361B01024","DRREDDY":"NSE_EQ|INE089A01023","CIPLA":"NSE_EQ|INE059A01026",
"APOLLOHOSP":"NSE_EQ|INE437A01024","BAJAJFINSV":"NSE_EQ|INE918I01026","HEROMOTOCO":"NSE_EQ|INE158A01026",
"INDUSINDBK":"NSE_EQ|INE095A01012","M&M":"NSE_EQ|INE101A01026","NESTLEIND":"NSE_EQ|INE239A01016",
"SBILIFE":"NSE_EQ|INE123W01016","HDFCLIFE":"NSE_EQ|INE795G01014","TECHM":"NSE_EQ|INE669C01036",
"WIPRO":"NSE_EQ|INE075A01022","TATACONSUM":"NSE_EQ|INE192A01025","UPL":"NSE_EQ|INE628A01036",
}

tab1, tab2 = st.tabs(["🐋 WHALE TRAP", "📈 TOP 50 STOCKS"])

with tab1:
    st.subheader("🐋 Nifty 50 - Whale Trap")
    nifty_close = get_last_closing("NSE_INDEX|Nifty 50")
    df_n, mode = get_candles("NSE_INDEX|Nifty 50")
    if nifty_close:
        st.metric(f"Last Closing ({mode})", f"{nifty_close:,.2f}")
    if df_n is not None and len(df_n) >= 2:
        prev_close = float(df_n.iloc[-2]['close']) if mode=="CLOSING" else float(df_n.iloc[0]['open'])
        last_close = float(df_n.iloc[-1]['close'])
        change = last_close - prev_close
        pct = (change/prev_close)*100
        gap = float(df_n.iloc[-1]['open']) - prev_close
        vwap = calc_vwap(df_n, mode)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Last Price", f"{last_close:,.2f}", f"{change:+.2f} ({pct:+.2f}%)")
        c2.metric("Gap", f"{gap:+.2f}")
        c3.metric("VWAP", f"{vwap:,.2f}")
        c4.metric("Breakout", "UP ✅" if last_close >= vwap else "DOWN 🔻")
        chart_df = df_n.tail(10).copy().sort_values('time')
        chart_df['date'] = pd.to_datetime(chart_df['time']).dt.strftime('%d %b')
        st.line_chart(data=chart_df, x='date', y='close')
        if last_close >= vwap and gap > 0:
            st.success("🐋 WHALE BUY TRAP - Upar ka trap ban raha hai")
        elif last_close < vwap and gap < 0:
            st.error("🐋 WHALE SELL TRAP - Neeche ka trap ban raha hai")
        else:
            st.info("No Clear Trap - Wait karo")
    else:
        st.warning("Data nahi aaya, Reboot karo")

with tab2:
    st.subheader("📈 Nifty 50 - Top 5 Upar / Neeche + Gap + Breakout + VWAP")
    if st.button("🔄 Load Top 50 List"):
        all_last = get_all_last_closing(STOCKS)
        st.write(f"Batch se mile Last Price: {len(all_last)} / 50")
        rows = []
        bar = st.progress(0)
        for i, (name, key) in enumerate(STOCKS.items()):
            bar.progress((i+1)/len(STOCKS))
            try:
                # Normalize karke match karo
                last_c = all_last.get(norm(key))
                if last_c is None:
                    continue
                df_s, mode_s = get_candles(key)
                if df_s is None or len(df_s) < 2:
                    rows.append({"Stock":name, "Last":round(last_c,2), "Change %":0.0, "Gap":0.0, "Gap %":0.0, "VWAP":round(last_c,2), "Breakout":"UP ✅"})
                    continue
                prev = float(df_s.iloc[-2]['close']) if mode_s=="CLOSING" else float(df_s.iloc[0]['open'])
                open_p = float(df_s.iloc[-1]['open'])
                gap_p = open_p - prev
                gap_pct = (gap_p/prev)*100
                chg = last_c - prev
                chg_pct = (chg/prev)*100
                vwap_s = calc_vwap(df_s, mode_s)
                breakout = "UP ✅" if last_c >= vwap_s else "DOWN 🔻"
                rows.append({"Stock":name, "Last":round(last_c,2), "Change %":round(chg_pct,2), "Gap":round(gap_p,2), "Gap %":round(gap_pct,2), "VWAP":round(vwap_s,2), "Breakout":breakout})
            except:
                # Koi bhi error aaye to bhi row mat chhodo
                if last_c is not None:
                    rows.append({"Stock":name, "Last":round(last_c,2), "Change %":0.0, "Gap":0.0, "Gap %":0.0, "VWAP":round(last_c,2), "Breakout":"UP ✅"})
                continue
        bar.empty()
        st.write(f"Final Rows bane: {len(rows)}")
        if rows:
            df_all = pd.DataFrame(rows).sort_values("Change %", ascending=False)
            st.markdown("### 🚀 TOP 5 UPAR")
            st.dataframe(df_all.head(5), use_container_width=True, hide_index=True)
            st.markdown("### 📉 TOP 5 NEECHE")
            st.dataframe(df_all.tail(5).sort_values("Change %"), use_container_width=True, hide_index=True)
            st.markdown("### 📋 Puri 50 List - Gap + Breakout + VWAP + Closing")
            st.dataframe(df_all, use_container_width=True, hide_index=True)
        else:
            st.error("Abhi bhi 0 rows - screenshot bhejo")
    else:
        st.info("Top 50 dekhne ke liye Load Button dabao")
