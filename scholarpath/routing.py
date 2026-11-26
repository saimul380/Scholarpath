"""Deterministic routing safeguards for common study-abroad intents."""

def looks_like_scholarship_question(text: str) -> bool:
    value = (text or "").lower()
    programme_search = ("find programme", "find me programme", "find me universities",
                        "suggest university", "suggest universities", "recommend university",
                        "recommend universities", "search programmes", "search universities",
                        "msc programmes", "master programmes")
    if any(term in value for term in programme_search):
        return False
    terms = ("scholarship", "scholarships", "daad", "erasmus mundus", "funding",
             "fully funded", "financial aid", "stipend", "grant", "tuition waiver",
             "funded master", "funded msc", "study grant")
    return any(term in value for term in terms)



def is_mixed_programme_funding_request(text: str) -> bool:
    """A message asking for both a university/programme and scholarship recommendations."""
    value = (text or "").lower()
    programme_terms = ("university", "universities", "programme", "program", "tuition-free",
                       "tuition is 0", "tuition fee is 0", "living cost", "living costs")
    funding_terms = ("scholarship", "scholarships", "funding", "financial aid", "fully funded")
    return any(x in value for x in programme_terms) and any(x in value for x in funding_terms)
