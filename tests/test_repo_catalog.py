from repoforge.repo_catalog import build_name_catalog, discover_name_catalog

def test_catalog_contains_category_and_names_only():
    catalog=build_name_catalog([
      {"name":"ARK","language":"Python","topics":["artificial-intelligence","research"],
       "files":["private.py"],"path":"src/private.py"},
      {"name":"Pipe-Web","language":"JavaScript","topics":["geospatial"]},
      {"name":"ARK","language":"Python","topics":["research"]}])
    assert catalog["repository_count"]==2
    research=next(x["repositories"] for x in catalog["categories"] if x["category"]=="Research")
    assert research==["ARK"]
    assert "private.py" not in str(catalog) and "src/private.py" not in str(catalog)

def test_discovery_preserves_partial_status():
    def discover(query,**kwargs):
        return {"repositories":[{"owner":"someone","name":"demo","language":"Python","private":False,"archived":False,"visibility":"public"}],
                "partial":True,"total_count":12,"pages_fetched":1}
    result=discover_name_catalog("language:python",discover,max_pages=1)
    assert result["partial"] is True
    assert result["categories"][0]["repositories"]==["demo"]
