import json
from openai import OpenAI
from app.config import settings

def analyze_persona(persona,pages):
    if not settings.openai_api_key:
        return [{"title":"AI-analyse niet geconfigureerd","category":"technical","severity":"medium",
          "url":settings.target_production_url,"evidence":"OPENAI_API_KEY ontbreekt; geen persona-analyse uitgevoerd.",
          "recommendation":"Configureer de API-sleutel.","confidence":1.0,"source":"crawler"}]
    client=OpenAI(api_key=settings.openai_api_key)
    payload={"task":"Simuleer een kritische bezoeker. Geef alleen concrete frictie die uit de pagina-inhoud blijkt. Verzin geen feiten. Als bewijs ontbreekt, geef geen bevinding.",
      "persona":persona,"pages":pages[:25],
      "output_schema":{"findings":[{"title":"string","category":"ux|content|seo|conversion|technical|trust","severity":"critical|high|medium|low","url":"string","evidence":"string","recommendation":"string","confidence":"0..1"}]}}
    response=client.chat.completions.create(model=settings.openai_model,response_format={"type":"json_object"},
      messages=[{"role":"system","content":"Je bent een onafhankelijke CRO-auditor. Scheid observatie van hypothese."},
                {"role":"user","content":json.dumps(payload,ensure_ascii=False)}],temperature=0.2)
    result=json.loads(response.choices[0].message.content or "{}")
    return [{**f,"source":"simulation"} for f in result.get("findings",[])]

def summarize(findings):
    return f"{len(findings)} bevinding(en) verzameld. Controleer bewijs en confidence; simulaties zijn geen bewezen klantdata."
