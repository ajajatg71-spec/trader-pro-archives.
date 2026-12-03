from datetime import date, datetime, timezone
import json
import pytest
from services.providers.massive_historical import MassiveHistoricalClient, MassiveAPIError

class Response:
    def __init__(self, value): self.value = value
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self): return json.dumps(self.value).encode()

def test_massive_paginated_ticker_snapshot_uses_historical_date_and_active_flag():
    calls=[]
    def opener(req, timeout):
        calls.append(req.full_url)
        if len(calls)==1:
            return Response({"status":"OK","results":[{"ticker":"AAA"}],"next_url":"https://api.massive.com/v3/reference/tickers?cursor=abc"})
        return Response({"status":"OK","results":[{"ticker":"BBB"}]})
    client=MassiveHistoricalClient("test-key", opener=opener)
    snap=client.universe_snapshot(as_of=date(2008,1,15))
    assert snap["symbols"] == ["AAA","BBB"]
    assert "date=2008-01-15" in calls[0] and "active=true" in calls[0]
    assert "apiKey=test-key" in calls[1]
    assert "retrospective_point_in_time_snapshot" in snap["availability_basis"]

def test_massive_pagination_rejects_external_host_to_prevent_key_leak():
    def opener(req, timeout):
        return Response({"status":"OK","results":[],"next_url":"https://attacker.example/steal"})
    client=MassiveHistoricalClient("secret", opener=opener)
    with pytest.raises(MassiveAPIError, match="outside the Massive API host"):
        client.list_tickers(as_of=date(2024,1,1))

def test_dividend_normalization_uses_conservative_declaration_availability():
    row={"id":"d1","ticker":"AAA","ex_dividend_date":"2025-02-10",
         "declaration_date":"2025-01-30","cash_amount":0.25,"currency":"USD"}
    event=MassiveHistoricalClient.dividend_to_event(row)
    assert event.available_at == datetime(2025,1,31,tzinfo=timezone.utc)
    assert event.ex_date == date(2025,2,10)

def test_split_normalization_refuses_inferred_availability():
    row={"id":"s1","ticker":"AAA","execution_date":"2025-03-10","split_from":1,"split_to":4}
    with pytest.raises(TypeError):
        MassiveHistoricalClient.split_to_event(row)
    with pytest.raises(ValueError, match="announcement timestamp"):
        MassiveHistoricalClient.split_to_event(row, available_at="2025-03-01T00:00:00Z")
