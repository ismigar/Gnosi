import pytest

from backend.domains.vault.citations.zotero_rdf import parse_zotero_rdf


def rdf_document(body):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns:z="http://www.zotero.org/namespaces/export#"
         xmlns:dc="http://purl.org/dc/elements/1.1/"
         xmlns:dcterms="http://purl.org/dc/terms/"
         xmlns:bib="http://purl.org/net/biblio#"
         xmlns:foaf="http://xmlns.com/foaf/0.1/">{body}</rdf:RDF>""".encode()


def test_zotero_export_keeps_nested_memberships_without_duplicating_items():
    data = rdf_document("""
<z:Collection rdf:about="#collection_1">
  <dc:title>Història</dc:title>
  <dcterms:hasPart rdf:resource="#collection_2"/>
  <dcterms:hasPart rdf:resource="#item_1"/>
</z:Collection>
<rdf:Description rdf:about="#collection_2">
  <rdf:type rdf:resource="http://www.zotero.org/namespaces/export#Collection"/>
  <dc:title>Arxius / Europa</dc:title>
  <dcterms:hasPart rdf:resource="#item_1"/>
</rdf:Description>
<bib:Article rdf:about="#item_1">
  <z:itemType>journalArticle</z:itemType>
  <dc:title>Article from Zotero</dc:title>
  <dc:date>2026</dc:date>
  <bib:authors>
    <rdf:Seq><rdf:li><foaf:Person><foaf:surname>Serra</foaf:surname></foaf:Person></rdf:li></rdf:Seq>
  </bib:authors>
  <dcterms:isPartOf>
    <bib:Journal><dc:title>Research Journal</dc:title><dc:identifier>DOI 10.1000/rdf</dc:identifier></bib:Journal>
  </dcterms:isPartOf>
</bib:Article>
<z:Attachment rdf:about="#item_2"><z:itemType>attachment</z:itemType><dc:title>An attachment</dc:title></z:Attachment>
""")
    [article] = parse_zotero_rdf(data)
    assert article["Title"] == "Article from Zotero"
    assert article["Authors"] == "Serra"
    assert article["DOI"] == "10.1000/rdf"
    assert article["Any"] == 2026
    assert article["Zotero Extras"]["collectionPaths"] == [["Història"], ["Història", "Arxius / Europa"]]


def test_zotero_export_rejects_dtd_and_cycles():
    with pytest.raises(ValueError, match="valid Zotero"):
        parse_zotero_rdf(b'<!DOCTYPE rdf [<!ENTITY text "example">]><rdf>&text;</rdf>')
    data = rdf_document("""
<z:Collection rdf:about="#collection_1">
  <dc:title>Cycle</dc:title><dcterms:hasPart rdf:resource="#collection_1"/>
</z:Collection>
""")
    with pytest.raises(ValueError, match="hierarchy"):
        parse_zotero_rdf(data)



def test_reference_to_an_earlier_blank_node_preserves_the_bibliography():
    [book] = parse_zotero_rdf(rdf_document("""
<foaf:Organization rdf:nodeID="publisher"><foaf:name>Reference Press</foaf:name></foaf:Organization>
<bib:Book rdf:about="#item_1">
  <z:itemType>book</z:itemType><dc:title>Reference book</dc:title>
  <dc:publisher rdf:nodeID="publisher"/>
</bib:Book>
"""))
    assert book["Editorial"] == "Reference Press"
