import httpx, logging
from communication.authentication import auth_headers

class ServerClient:
    def __init__(self, base_url, token="", verify=True, timeout=10, enrollment_code=""):
        self.base=base_url.rstrip("/"); self.token=token; self.enrollment_code=enrollment_code
        self.client=httpx.Client(verify=verify,timeout=timeout,headers={"Accept":"application/json"})
        if self.base.startswith("http://"):
            logging.warning("Central Server URL is plain HTTP: the agent token and event metadata are sent unencrypted. Use HTTPS outside local testing.")
    def register(self, hostname, os_name, version):
        headers={"X-Enrollment-Code":self.enrollment_code} if self.enrollment_code else {}
        r=self.client.post(self.base+"/api/v1/agents/register",json={
            "hostname":hostname,"operating_system":os_name,"agent_version":version},headers=headers)
        r.raise_for_status(); data=r.json()
        self.token=data.get("token",self.token)
        return data
    def heartbeat(self,payload):
        r=self.client.post(self.base+"/api/v1/agents/heartbeat",json=payload,headers=auth_headers(self.token))
        r.raise_for_status(); return r.json() if r.content else {}
    def send_batch(self,events):
        """Returns the ids the server confirms it now holds. Order of preference:
        acknowledged_event_ids (new + already-stored duplicates, current server) -> accepted_event_ids + duplicate_event_ids
        -> accepted_event_ids alone (legacy server). Without counting duplicates as delivered, a batch whose first response
        was lost would be re-sent forever."""
        r=self.client.post(self.base+"/api/v1/activity/batch",json={"events":events},headers=auth_headers(self.token))
        r.raise_for_status(); data=r.json()
        sent={e["event_id"] for e in events}
        if data.get("acknowledged_event_ids") is not None: ids=data["acknowledged_event_ids"]
        elif data.get("accepted_event_ids") is not None: ids=list(data["accepted_event_ids"])+list(data.get("duplicate_event_ids") or [])
        elif data.get("accepted") is True: ids=list(sent)
        else: ids=[]
        return [i for i in ids if i in sent]   # never acknowledge ids we did not send
    def close(self): self.client.close()
