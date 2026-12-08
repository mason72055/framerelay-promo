"""Read-only: asks Buffer what happened to the scheduled promo posts. Posts nothing, changes nothing."""
import json, post
def show(x): print(json.dumps(x, indent=1)[:6000])
# 1) what fields does a Post have, and what does the posts query take?
t = post.q('{ __type(name:"Post"){ fields { name type { name kind ofType { name kind } } } } }')
print("POST FIELDS:", [f["name"] for f in t["__type"]["fields"]])
qt = post.q('{ __schema { queryType { fields { name args { name type { name kind ofType { name kind ofType { name } } } } } } } }')
for f in qt["__schema"]["queryType"]["fields"]:
    if "post" in f["name"].lower(): show(f)
for n in ("PostsInput", "PostsFiltersInput", "PostStatus"):
    try:
        show(post.q('query($n:String!){ __type(name:$n){ inputFields { name type { name kind ofType { name } } } enumValues { name } } }', {"n": n}))
    except Exception as e: print(n, e)
# 2) the posts themselves
orgs = post.q("query { account { organizations { id name } } }")["account"]["organizations"]
chs = post.channels(); print("CHANNELS:", [(c["service"], c["name"], c["id"]) for c in chs])
fields = [f["name"] for f in t["__type"]["fields"]]
want = [f for f in ("id","status","dueAt","sentAt","createdAt","text","externalLink","channelService","channelId") if f in fields]
extra = ""
if "error" in fields: extra = " error { message } "
for o in orgs:
    for attempt in (
        'query($o: OrganizationId!){ posts(first: 60, input:{organizationId:$o}) { edges { node { %s %s } } } }',
        'query($o: OrganizationId!){ posts(input:{organizationId:$o}) { edges { node { %s %s } } } }',
    ):
        try:
            r = post.q(attempt % (" ".join(want), extra), {"o": o["id"]})
            for e in r["posts"]["edges"]:
                n = e["node"]; n["text"] = (n.get("text") or "")[:60]; print(json.dumps(n))
            break
        except Exception as e:
            print("query failed:", str(e)[:600])
