import os
import requests
from flask import Flask, render_template, jsonify, request
from dotenv import load_dotenv

# .env dosyasındaki ortam değişkenlerini yükle
load_dotenv()

app = Flask(__name__)

# Finnhub konfigürasyonu
FINNHUB_API_KEY = os.environ.get("FINNHUB_API_KEY")
FINNHUB_BASE_URL = "https://finnhub.io/api/v1"

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/quote/<symbol>")
def get_quote(symbol):
    """Anlık fiyat, açılış ve kapanış verilerini getirir."""
    if not FINNHUB_API_KEY or FINNHUB_API_KEY == "your_api_key_here":
        return jsonify({"error": "API anahtarı eksik"}), 500
        
    url = f"{FINNHUB_BASE_URL}/quote"
    params = {"symbol": symbol.upper(), "token": FINNHUB_API_KEY}
    
    def generate_mock_quote(symbol):
        import random
        # BIST için gerçekçi baz fiyatlar (ornek)
        bist_bases = {
            'THYAO': 295.50, 'ASELS': 62.40, 'GARAN': 114.20,
            'TUPRS': 168.90, 'KCHOL': 225.10, 'BIMAS': 485.50
        }
        
        base_price = bist_bases.get(symbol.upper(), sum(ord(c) for c in symbol) / 1.5)
        
        change = random.uniform(-base_price * 0.04, base_price * 0.04)
        current = base_price + change
        open_price = base_price
        high = max(base_price, current) + random.uniform(0, base_price*0.02)
        low = min(base_price, current) - random.uniform(0, base_price*0.02)
        is_turkish = symbol.upper() in ['THYAO', 'ASELS', 'GARAN', 'TUPRS', 'KCHOL', 'BIMAS']
        return {
            "current_price": round(current, 2),
            "open_price": round(open_price, 2),
            "previous_close": round(base_price, 2),
            "change": round(change, 2),
            "change_percent": round((change / base_price) * 100, 2),
            "high": round(high, 2),
            "low": round(low, 2),
            "currency": "TRY" if is_turkish else "USD"
        }
    
    def try_yfinance_quote(sym):
        import yfinance as yf
        try:
            # Önce orijinal sembolü dene, boşsa ve BIST şirketiyse sonuna .IS ekleyip dene
            ticker = yf.Ticker(sym)
            df = ticker.history(period="2d")
            if df.empty:
                sym_is = sym + ".IS"
                df = yf.Ticker(sym_is).history(period="2d")
                c_str = "TRY"
            else:
                c_str = "USD"
                
            if not df.empty:
                current = float(df['Close'].iloc[-1])
                open_price = float(df['Open'].iloc[-1])
                high = float(df['High'].iloc[-1])
                low = float(df['Low'].iloc[-1])
                prev_close = float(df['Close'].iloc[-2]) if len(df) > 1 else current
                change = current - prev_close
                change_percent = (change / prev_close) * 100 if prev_close else 0
                return {
                    "current_price": round(current, 2),
                    "open_price": round(open_price, 2),
                    "previous_close": round(prev_close, 2),
                    "change": round(change, 2),
                    "change_percent": round(change_percent, 2),
                    "high": round(high, 2),
                    "low": round(low, 2),
                    "currency": c_str
                }
        except Exception:
            pass
        return None
        
    try:
        response = requests.get(url, params=params)
        
        if response.status_code == 403 or response.status_code == 401 or response.status_code == 429:
            yf_data = try_yfinance_quote(symbol)
            if yf_data: return jsonify(yf_data)
            return jsonify(generate_mock_quote(symbol))
            
        response.raise_for_status()
        data = response.json()
        
        # Eğer quote verisi gelmemişse de s==no_data olmayabilir ancak 'c' yoksa mock/yflamak faydalı
        if "c" not in data or data["c"] == 0:
            yf_data = try_yfinance_quote(symbol)
            if yf_data: return jsonify(yf_data)
            return jsonify(generate_mock_quote(symbol))
        
        return jsonify({
            "current_price": data.get("c"),
            "open_price": data.get("o"),
            "previous_close": data.get("pc"),
            "change": data.get("d"),
            "change_percent": data.get("dp"),
            "high": data.get("h"),
            "low": data.get("l"),
            "currency": "USD"
        })
    except Exception as e:
        yf_data = try_yfinance_quote(symbol)
        if yf_data: return jsonify(yf_data)
        return jsonify(generate_mock_quote(symbol))

@app.route("/api/news/<symbol>")
def get_news(symbol):
    """Şirkete ait güncel haberleri getirir."""
    if not FINNHUB_API_KEY or FINNHUB_API_KEY == "your_api_key_here":
        return jsonify({"error": "API anahtarı eksik"}), 500
        
    import datetime
    
    # Son 7 günün haberlerini alalım
    end_date = datetime.date.today().strftime("%Y-%m-%d")
    start_date = (datetime.date.today() - datetime.timedelta(days=7)).strftime("%Y-%m-%d")
    
    url = f"{FINNHUB_BASE_URL}/company-news"
    params = {
        "symbol": symbol.upper(),
        "from": start_date,
        "to": end_date,
        "token": FINNHUB_API_KEY
    }
    
    try:
        response = requests.get(url, params=params)
        
        if response.status_code == 403 or response.status_code == 401:
            return jsonify([]) # Hata yerine boş haber listesi dön
            
        response.raise_for_status()
        data = response.json()
        
        # Sadece en güncel 5 haberi dönelim
        news_list = data[:5] if isinstance(data, list) else []
        return jsonify(news_list)
    except Exception as e:
        return jsonify([])

@app.route("/api/history/<symbol>")
def get_history(symbol):
    """Geçmiş verileri (candle) getirir. Finnhub kısıtlamasına karşı mock yedekli."""
    import datetime
    import time
    import random
    
    range_param = request.args.get('range', '1M')
    
    if range_param == '1W':
        days = 7
        resolution = 'D'
    elif range_param == '1M':
        days = 30
        resolution = 'D'
    elif range_param == '1Y':
        days = 365
        resolution = 'W'
    elif range_param == '5Y':
        days = 365 * 5
        resolution = 'M'
    else:
        days = 30
        resolution = 'D'
        
    end_time = int(time.time())
    start_time = end_time - (days * 24 * 60 * 60)
    
    if not FINNHUB_API_KEY or FINNHUB_API_KEY == "your_api_key_here":
        return jsonify({"error": "API anahtarı eksik"}), 500
        
    url = f"{FINNHUB_BASE_URL}/stock/candle"
    params = {
        "symbol": symbol.upper(),
        "resolution": resolution,
        "from": start_time,
        "to": end_time,
        "token": FINNHUB_API_KEY
    }
    
    def generate_mock_data(symbol, num_days):
        # Gerçekçi bir borsa trendi (random walk) oluşturalım
        bist_bases = {
            'THYAO': 295.50, 'ASELS': 62.40, 'GARAN': 114.20,
            'TUPRS': 168.90, 'KCHOL': 225.10, 'BIMAS': 485.50
        }
        base_price = bist_bases.get(symbol.upper(), sum(ord(c) for c in symbol) / 2.0)
        
        timestamps = []
        close_prices = []
        
        num_points = min(num_days, 100)
        step = (num_days * 24 * 60 * 60) / num_points
        
        current_time = start_time
        current_price = base_price
        
        volatility = 0.05 if num_days > 100 else 0.03
        
        for _ in range(int(num_points)):
            timestamps.append(int(current_time))
            change_percent = random.uniform(-volatility, volatility * 1.05) 
            current_price = current_price * (1 + change_percent)
            close_prices.append(round(current_price, 2))
            current_time += step
            
        return {
            "s": "ok",
            "t": timestamps,
            "c": close_prices
        }
    
    def try_yfinance_history(sym, r_param):
        import yfinance as yf
        try:
            yf_period = "1mo"
            if r_param == '1W': yf_period = "5d"
            elif r_param == '1M': yf_period = "1mo"
            elif r_param == '1Y': yf_period = "1y"
            elif r_param == '5Y': yf_period = "5y"
            
            df = yf.Ticker(sym).history(period=yf_period)
            if df.empty:
                df = yf.Ticker(sym + ".IS").history(period=yf_period)
                
            if not df.empty:
                timestamps = [int(x.timestamp()) for x in df.index]
                close_prices = [round(float(p), 2) for p in df['Close'].tolist()]
                return {
                    "s": "ok",
                    "t": timestamps,
                    "c": close_prices
                }
        except Exception:
            pass
        return None
    
    try:
        response = requests.get(url, params=params)
        
        if response.status_code == 403:
            yf_hist = try_yfinance_history(symbol, range_param)
            if yf_hist: return jsonify(yf_hist)
            return jsonify(generate_mock_data(symbol, days))
            
        response.raise_for_status()
        data = response.json()
        
        if data.get("s") == "no_data":
             yf_hist = try_yfinance_history(symbol, range_param)
             if yf_hist: return jsonify(yf_hist)
             return jsonify(generate_mock_data(symbol, days))
             
        return jsonify(data)
    except Exception as e:
        yf_hist = try_yfinance_history(symbol, range_param)
        if yf_hist: return jsonify(yf_hist)
        return jsonify(generate_mock_data(symbol, days))

@app.route("/api/rates")
def get_rates():
    """Kur ve altın fiyatlarını döner (Gerçekçi mock değerler)."""
    import random
    usd = 34.20 + random.uniform(-0.05, 0.05)
    eur = usd * 1.085 + random.uniform(-0.05, 0.05)
    gbp = usd * 1.265 + random.uniform(-0.05, 0.05)
    gold = 2650.0 + random.uniform(-5, 5) # ONS Altın
    
    return jsonify({
        "USD/TRY": { "price": round(usd, 4), "change": round(random.uniform(-0.2, 0.2), 2) },
        "EUR/TRY": { "price": round(eur, 4), "change": round(random.uniform(-0.2, 0.2), 2) },
        "GBP/TRY": { "price": round(gbp, 4), "change": round(random.uniform(-0.2, 0.2), 2) },
        "XAU/USD": { "price": round(gold, 2), "change": round(random.uniform(-0.1, 0.4), 2) }
    })

if __name__ == "__main__":
    app.run(debug=True, port=5001) # Farklı port verebiliriz projelere çakışmasın diye
