from app.config import settings
from datetime import date, timedelta

def ga4_status():
    ok=bool(settings.ga4_property_id and settings.google_application_credentials)
    return {"source":"GA4","status":"configured" if ok else "not_configured","mode":"aggregate_read_only"}

def gsc_status():
    ok=bool(settings.gsc_site_url and settings.google_application_credentials)
    return {"source":"Search Console","status":"configured" if ok else "not_configured","mode":"read_only"}

def fetch_ga4_summary(start_date="28daysAgo",end_date="yesterday"):
    if not settings.ga4_property_id or not settings.google_application_credentials:
        return {"status":"not_configured","rows":[]}
    from google.analytics.data_v1beta import BetaAnalyticsDataClient
    from google.analytics.data_v1beta.types import RunReportRequest,DateRange,Metric,Dimension
    client=BetaAnalyticsDataClient()
    req=RunReportRequest(property=f"properties/{settings.ga4_property_id}",date_ranges=[DateRange(start_date=start_date,end_date=end_date)],
      dimensions=[Dimension(name="pagePath")],metrics=[Metric(name="sessions"),Metric(name="engagedSessions"),Metric(name="keyEvents")])
    res=client.run_report(req)
    return {"status":"ok","rows":[{"page_path":r.dimension_values[0].value,"sessions":r.metric_values[0].value,
      "engaged_sessions":r.metric_values[1].value,"key_events":r.metric_values[2].value} for r in res.rows]}

def fetch_gsc_summary(start_date=None,end_date=None):
    if not settings.gsc_site_url or not settings.google_application_credentials:
        return {"status":"not_configured","rows":[]}
    end_date=end_date or (date.today()-timedelta(days=1)).isoformat()
    start_date=start_date or (date.today()-timedelta(days=28)).isoformat()
    from googleapiclient.discovery import build
    from google.oauth2 import service_account
    creds=service_account.Credentials.from_service_account_file(settings.google_application_credentials,
      scopes=["https://www.googleapis.com/auth/webmasters.readonly"])
    svc=build("searchconsole","v1",credentials=creds,cache_discovery=False)
    result=svc.searchanalytics().query(siteUrl=settings.gsc_site_url,body={"startDate":start_date,"endDate":end_date,"dimensions":["page"],"rowLimit":250}).execute()
    return {"status":"ok","rows":result.get("rows",[])}
