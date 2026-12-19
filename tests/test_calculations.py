from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import Workbook

from docecho.server import make_app
from evals import sign_in


def test_tables(tmp_path):
    # No model methods. Any attempted model call fails this test.
    with TestClient(make_app(tmp_path, object()), base_url="http://127.0.0.1:8765",
                    headers={"x-docecho":"local"}) as client:
        sign_in(client,tmp_path)
        path = "/api/chats/" + client.post("/api/chats").json()["id"]
        def upload(name, data):
            return client.post(path+"/files", params={"name":name},content=data).raise_for_status().json()
        def query(text):
            return client.post(path+"/ask", json={"question":text})
        def answer(text):
            return query(text).raise_for_status().json()["turns"][-1]["answer"]

        upload("sales.csv", b'Team,Revenue,Label\nBlue,0.10,"Hello, there"\nBlue,0.20,x\nRed,"1,200",y\nRed,,z')
        assert "**1200.3**" in answer("What is the total Revenue?")
        assert "**400.1**" in answer("Average Revenue")
        assert "**0.1**" in answer("min Revenue")
        assert "**1200**" in answer("max Revenue")
        assert "**4**" in answer("Count Label")
        assert "**3**" in answer("Count Revenue")
        result = answer("Total revenue by Team")
        assert "**0.3**" in result and "**1200**" in result
        top = answer("Which team has the highest total revenue?")
        assert "Red" in top and "Blue" not in top and "**1200**" in top
        tied = answer("Which team has the lowest count of Label?")
        assert "Blue" in tied and "Red" in tied
        assert query("total Label").status_code == 400
        assert query("total Revenue where Team = Blue").status_code == 400
        assert query("sum Revenue; drop table docs").status_code == 400

        book, file = Workbook(), BytesIO()
        sheet = book.active
        sheet.title = "June"
        sheet.append(["Team","Revenue"])
        sheet.append(["One | Two", -100])
        sheet.append([None, None])
        sheet.append(["One | Two", 210])
        book.save(file)
        data = upload("book.xlsx", file.getvalue())
        assert query("Total Revenue").status_code == 400
        assert "**110**" in answer("sum revenue in June")
        last = query("Total Revenue by Team in book.xlsx/June").json()["turns"][-1]
        assert "One | Two" in last["answer"] and "B2:B4" in last["sources"][0]["body"]
        assert last["steps"] == ["Calculated locally with DuckDB"]
        assert "**1200.3**" in answer("sum Revenue in sales.csv")
        doc = next(d["id"] for d in data["docs"] if d["name"] == "book.xlsx")
        assert client.delete(path+"?doc="+doc).is_success
        assert query("sum revenue in June").status_code == 400
        assert "**1200.3**" in answer("Total Revenue")
