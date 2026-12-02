from app.search import search_documents

class Doc:
    def __init__(self, title, text="", category="Нормативный документ", number=""):
        self.title, self.text, self.category, self.number = title, text, category, number

def test_search_returns_relevant_document():
    docs = [Doc("Федеральный закон о банкротстве", "Процедура конкурсного производства")]
    result = search_documents("конкурсное производство", docs)
    assert result
