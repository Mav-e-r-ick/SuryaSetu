"""
OpenADR 2.0b messages between the DISCOM / SLDC (VTN) and SuryaSetu (VEN).

* `distribute_event` - DISCOM asks DT #4417 for a LOAD_DISPATCH reduction over the evening window.
* `update_report`    - SuryaSetu reports the telemetry of what was delivered (15-min intervals).
* `register_flex`    - SuryaSetu advertises the aggregated, dispatchable kW of many DTs.

The XML follows the OpenADR 2.0b payload structure (ei / oadr / xcal / strm namespaces).
It is generated for the demo and for an integration test against an open-source VTN
(e.g. OpenLEADR); schema-validate against the Alliance XSDs before a field pilot.
"""
from __future__ import annotations

import datetime as dt
import uuid
from xml.sax.saxutils import escape

NS = ('xmlns:oadr="http://openadr.org/oadr-2.0b/2012/07" xmlns:ei="http://docs.oasis-open.org/ns/energyinterop/201110" '
      'xmlns:pyld="http://docs.oasis-open.org/ns/energyinterop/201110/payloads" '
      'xmlns:xcal="urn:ietf:params:xml:ns:icalendar-2.0" xmlns:strm="urn:ietf:params:xml:ns:icalendar-2.0:stream" '
      'xmlns:emix="http://docs.oasis-open.org/ns/emix/2011/06"')


def _iso(t: dt.datetime):
    return t.strftime("%Y-%m-%dT%H:%M:%S+05:30")


def _intervals(values, minutes=15, tag="ei:signalPayload"):
    out = []
    for i, v in enumerate(values):
        out.append(f"""        <ei:interval>
          <xcal:duration><xcal:duration>PT{minutes}M</xcal:duration></xcal:duration>
          <xcal:uid><xcal:text>{i}</xcal:text></xcal:uid>
          <{tag}><ei:payloadFloat><ei:value>{v:.2f}</ei:value></ei:payloadFloat></{tag.split()[0]}>
        </ei:interval>""")
    return "\n".join(out)


def distribute_event(ven_id: str, resource: str, start: dt.datetime, kw_targets, vtn="DISCOM-VTN-01",
                     priority=1, event_id=None):
    event_id = event_id or f"evt-{uuid.uuid4().hex[:10]}"
    n = len(kw_targets)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<oadr:oadrPayload {NS}>
 <oadr:oadrSignedObject>
  <oadr:oadrDistributeEvent ei:schemaVersion="2.0b">
   <pyld:requestID>{uuid.uuid4().hex[:12]}</pyld:requestID>
   <ei:vtnID>{escape(vtn)}</ei:vtnID>
   <oadr:oadrEvent>
    <ei:eiEvent>
     <ei:eventDescriptor>
      <ei:eventID>{event_id}</ei:eventID>
      <ei:modificationNumber>0</ei:modificationNumber>
      <ei:priority>{priority}</ei:priority>
      <ei:eiMarketContext><emix:marketContext>http://discom.example/dt-peak-relief</emix:marketContext></ei:eiMarketContext>
      <ei:createdDateTime>{_iso(start - dt.timedelta(hours=4))}</ei:createdDateTime>
      <ei:eventStatus>far</ei:eventStatus>
      <ei:testEvent>false</ei:testEvent>
     </ei:eventDescriptor>
     <ei:eiActivePeriod>
      <xcal:properties>
       <xcal:dtstart><xcal:date-time>{_iso(start)}</xcal:date-time></xcal:dtstart>
       <xcal:duration><xcal:duration>PT{15 * n}M</xcal:duration></xcal:duration>
       <ei:x-eiNotification><xcal:duration>PT4H</xcal:duration></ei:x-eiNotification>
      </xcal:properties>
      <xcal:components xsi:nil="true" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"/>
     </ei:eiActivePeriod>
     <ei:eiEventSignals>
      <ei:eiEventSignal>
       <strm:intervals>
{_intervals(kw_targets)}
       </strm:intervals>
       <ei:signalName>LOAD_DISPATCH</ei:signalName>
       <ei:signalType>delta</ei:signalType>
       <ei:signalID>sig-{event_id}</ei:signalID>
       <emix:itemBase><oadr:powerReal><oadr:itemDescription>RealPower</oadr:itemDescription><oadr:itemUnits>W</oadr:itemUnits><emix:siScaleCode>k</emix:siScaleCode><oadr:powerAttributes><oadr:hertz>50</oadr:hertz><oadr:voltage>415</oadr:voltage><oadr:ac>true</oadr:ac></oadr:powerAttributes></oadr:powerReal></emix:itemBase>
      </ei:eiEventSignal>
     </ei:eiEventSignals>
     <ei:eiTarget><ei:resourceID>{escape(resource)}</ei:resourceID><ei:venID>{escape(ven_id)}</ei:venID></ei:eiTarget>
    </ei:eiEvent>
    <oadr:oadrResponseRequired>always</oadr:oadrResponseRequired>
   </oadr:oadrEvent>
  </oadr:oadrDistributeEvent>
 </oadr:oadrSignedObject>
</oadr:oadrPayload>
"""


def update_report(ven_id: str, resource: str, start: dt.datetime, kw_delivered, report_name="TELEMETRY_USAGE"):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<oadr:oadrPayload {NS}>
 <oadr:oadrSignedObject>
  <oadr:oadrUpdateReport ei:schemaVersion="2.0b">
   <pyld:requestID>{uuid.uuid4().hex[:12]}</pyld:requestID>
   <oadr:oadrReport>
    <xcal:dtstart><xcal:date-time>{_iso(start)}</xcal:date-time></xcal:dtstart>
    <xcal:duration><xcal:duration>PT{15 * len(kw_delivered)}M</xcal:duration></xcal:duration>
    <strm:intervals>
{_intervals(kw_delivered, tag="oadr:oadrReportPayload")}
    </strm:intervals>
    <ei:eiReportID>rep-{uuid.uuid4().hex[:8]}</ei:eiReportID>
    <ei:reportRequestID>rr-{escape(resource)}</ei:reportRequestID>
    <ei:reportSpecifierID>{escape(resource)}-delivered-kw</ei:reportSpecifierID>
    <ei:reportName>{report_name}</ei:reportName>
    <ei:createdDateTime>{_iso(start + dt.timedelta(minutes=15 * len(kw_delivered)))}</ei:createdDateTime>
   </oadr:oadrReport>
   <ei:venID>{escape(ven_id)}</ei:venID>
  </oadr:oadrUpdateReport>
 </oadr:oadrSignedObject>
</oadr:oadrPayload>
"""


def register_flex(ven_id: str, dts: list[tuple[str, float]], start: dt.datetime):
    rows = "\n".join(
        f'     <oadr:oadrReportDescription><ei:rID>{escape(d)}</ei:rID><ei:reportSubject><ei:resourceID>{escape(d)}</ei:resourceID></ei:reportSubject>'
        f'<ei:readingType>Projected</ei:readingType><oadr:oadrSamplingRate><oadr:oadrMinPeriod>PT15M</oadr:oadrMinPeriod></oadr:oadrSamplingRate>'
        f'<!-- available reduction {kw:.1f} kW --></oadr:oadrReportDescription>' for d, kw in dts)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<oadr:oadrPayload {NS}>
 <oadr:oadrSignedObject>
  <oadr:oadrRegisterReport ei:schemaVersion="2.0b">
   <pyld:requestID>{uuid.uuid4().hex[:12]}</pyld:requestID>
   <oadr:oadrReport>
    <ei:reportSpecifierID>suryasetu-flex-{start:%Y%m%d}</ei:reportSpecifierID>
    <ei:reportName>METADATA_TELEMETRY_STATUS</ei:reportName>
{rows}
   </oadr:oadrReport>
   <ei:venID>{escape(ven_id)}</ei:venID>
  </oadr:oadrRegisterReport>
 </oadr:oadrSignedObject>
</oadr:oadrPayload>
"""
