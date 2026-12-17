"""Category/name-only repository catalogue; never indexes repository files."""
from __future__ import annotations
from collections import defaultdict
from typing import Any, Callable

def repository_categories(record: dict[str, Any]) -> list[str]:
    topics={v.casefold() for v in record.get("topics",[]) if isinstance(v,str)}
    language=str(record.get("language") or "").casefold()
    mapping={"machine-learning":"AI / Machine Learning","deep-learning":"AI / Machine Learning",
      "artificial-intelligence":"AI / Machine Learning","security":"Security","cybersecurity":"Security",
      "developer-tools":"Developer Tools","devtools":"Developer Tools","web":"Web Development",
      "frontend":"Web Development","backend":"Backend Systems","database":"Data / Databases",
      "data-science":"Data / Databases","robotics":"Robotics","game-development":"Games",
      "education":"Education","research":"Research","geospatial":"Maps / Geospatial","gis":"Maps / Geospatial"}
    categories={mapping[t] for t in topics if t in mapping}
    if language in {"python","jupyter notebook"}: categories.add("Python")
    elif language in {"javascript","typescript"}: categories.add("Web Development")
    elif language in {"rust","go","c","c++"}: categories.add("Systems")
    return sorted(categories or {"Other"})

def build_name_catalog(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Return category -> unique display names only; discard all other fields."""
    grouped: dict[str,set[str]]=defaultdict(set)
    for row in records:
        if not isinstance(row,dict): continue
        name=row.get("name")
        if isinstance(name,str) and name.strip():
            for category in repository_categories(row): grouped[category].add(name.strip())
    categories=[{"category":cat,"repositories":sorted(names,key=str.casefold)}
                for cat,names in sorted(grouped.items(),key=lambda item:item[0].casefold())]
    return {"categories":categories,
            "repository_count":len({n for names in grouped.values() for n in names}),
            "content_scope":"repository names and category labels only; no source files, paths, or file contents"}

def discover_name_catalog(query: str, discover: Callable[...,dict[str,Any]], **limits: Any) -> dict[str,Any]:
    """Adapt bounded GitHub repository discovery into a names-only directory."""
    result=discover(query,**limits)
    records=result.get("repositories",[])
    catalog=build_name_catalog(records if isinstance(records,list) else [])
    catalog.update({"query":query,"partial":bool(result.get("partial",True)),
      "source":"GitHub repository search","source_total":result.get("total_count"),
      "pages_fetched":result.get("pages_fetched")})
    return catalog
