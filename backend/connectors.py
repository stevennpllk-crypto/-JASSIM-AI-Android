"""Small, keyless public-data connectors for JASSIM AI.

These integrations enrich the private Ollama assistant; they never replace its
inference engine. Only fixed, allow-listed HTTPS API hosts are contacted.
"""
import json
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

TIMEOUT = 12
MAX_BYTES = 1_000_000
HEADERS = {"User-Agent": "JASSIM-AI/0.7 (public-data-connectors)"}

CATALOG = [
    {"id": "wikipedia", "name": "Wikipedia", "category": "معرفة عامة", "description": "بحث موسوعي متعدد اللغات", "auth": "لا يحتاج مفتاحاً", "enabled": True},
    {"id": "arxiv", "name": "arXiv", "category": "بحث علمي", "description": "أبحاث الفيزياء والرياضيات والحوسبة والذكاء الاصطناعي", "auth": "لا يحتاج مفتاحاً", "enabled": True},
    {"id": "crossref", "name": "Crossref", "category": "مراجع أكاديمية", "description": "بيانات الأوراق العلمية وDOI والاستشهادات", "auth": "لا يحتاج مفتاحاً", "enabled": True},
    {"id": "github", "name": "GitHub", "category": "برمجة", "description": "اكتشاف المستودعات والمشاريع البرمجية العامة", "auth": "لا يحتاج رمزاً للبحث العام", "enabled": True},
    {"id": "open_meteo", "name": "Open-Meteo", "category": "طقس ومناخ", "description": "الطقس الحالي والتوقعات العالمية", "auth": "لا يحتاج مفتاحاً", "enabled": True},
]

def _get_json(url):
    req = urllib.request.Request(url, headers={**HEADERS, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("connector_response_too_large")
    return json.loads(raw.decode("utf-8"))

def _get_xml(url):
    req = urllib.request.Request(url, headers={**HEADERS, "Accept": "application/atom+xml, application/xml"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("connector_response_too_large")
    return ET.fromstring(raw)

def _query(value):
    value = str(value or "").strip()
    if not value or len(value) > 300:
        raise ValueError("query_must_be_1_to_300_chars")
    return value

def _wikipedia(q):
    params = urllib.parse.urlencode({"action":"query","list":"search","srsearch":q,"format":"json","utf8":1,"srlimit":5})
    data = _get_json("https://en.wikipedia.org/w/api.php?" + params)
    results = []
    for item in data.get("query", {}).get("search", []):
        title = str(item.get("title", ""))[:240]
        results.append({"title": title, "snippet": str(item.get("snippet", "")).replace("<span class=\"searchmatch\">","").replace("</span>","")[:900], "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))})
    return {"connector":"wikipedia","results":results}

def _arxiv(q):
    params = urllib.parse.urlencode({"search_query":"all:" + q,"start":0,"max_results":5,"sortBy":"relevance"})
    root = _get_xml("https://export.arxiv.org/api/query?" + params)
    ns = {"a":"http://www.w3.org/2005/Atom"}
    results = []
    for item in root.findall("a:entry", ns):
        title = " ".join((item.findtext("a:title", default="", namespaces=ns)).split())
        summary = " ".join((item.findtext("a:summary", default="", namespaces=ns)).split())
        link = item.find("a:id", ns)
        results.append({"title":title[:240],"snippet":summary[:900],"url":link.text if link is not None else ""})
    return {"connector":"arxiv","results":results}

def _crossref(q):
    params = urllib.parse.urlencode({"query.bibliographic":q,"rows":5,"select":"title,author,published,DOI,URL,container-title"})
    data = _get_json("https://api.crossref.org/works?" + params)
    results = []
    for item in data.get("message", {}).get("items", []):
        title = (item.get("title") or [""])[0]
        authors = item.get("author") or []
        author_text = ", ".join(" ".join(filter(None,[a.get("given"),a.get("family")])) for a in authors[:3])
        date = item.get("published", {}).get("date-parts", [[None]])[0]
        year = str(date[0]) if date and date[0] else ""
        results.append({"title":str(title)[:240],"snippet":("المؤلفون: "+author_text+" · السنة: "+year)[:900],"url":item.get("URL") or ("https://doi.org/"+item["DOI"] if item.get("DOI") else "")})
    return {"connector":"crossref","results":results}

def _github(q):
    params = urllib.parse.urlencode({"q":q,"sort":"stars","order":"desc","per_page":5})
    data = _get_json("https://api.github.com/search/repositories?" + params)
    results = []
    for item in data.get("items", []):
        results.append({"title":str(item.get("full_name",""))[:240],"snippet":str(item.get("description") or "مستودع برمجي عام")[:900],"url":item.get("html_url","")})
    return {"connector":"github","results":results}

def _weather(q):
    params = urllib.parse.urlencode({"name":q,"count":1,"language":"ar","format":"json"})
    places = _get_json("https://geocoding-api.open-meteo.com/v1/search?" + params)
    matches = places.get("results") or []
    if not matches:
        return {"connector":"open_meteo","location":q,"results":[],"message":"لم يتم العثور على الموقع"}
    place = matches[0]
    forecast_params = urllib.parse.urlencode({"latitude":place["latitude"],"longitude":place["longitude"],"current":"temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,wind_speed_10m","daily":"temperature_2m_max,temperature_2m_min,precipitation_probability_max","forecast_days":3,"timezone":"auto"})
    forecast = _get_json("https://api.open-meteo.com/v1/forecast?" + forecast_params)
    return {"connector":"open_meteo","location":", ".join(filter(None,[place.get("name"),place.get("admin1"),place.get("country")])), "current":forecast.get("current",{}),"daily":forecast.get("daily",{}),"units":forecast.get("current_units",{})}

def run_connector(connector, query):
    q = _query(query)
    handlers = {"wikipedia":_wikipedia,"arxiv":_arxiv,"crossref":_crossref,"github":_github,"open_meteo":_weather}
    if connector not in handlers:
        raise ValueError("connector_not_supported")
    try:
        return handlers[connector](q)
    except (urllib.error.URLError, TimeoutError, OSError, ET.ParseError, json.JSONDecodeError) as exc:
        raise RuntimeError("connector_temporarily_unavailable:" + type(exc).__name__) from exc
