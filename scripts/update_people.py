import html
import json
import os
import re
import urllib.request

LOGIN = "TunSopheak"
README = "README.md"
SPONSOR_URL = f"https://github.com/sponsors/{LOGIN}"
PER_ROW = 6

# private sponsors are never included
QUERY = """
query($login: String!) {
  user(login: $login) {
    sponsorshipsAsMaintainer(first: 100, includePrivate: false, activeOnly: true) {
      nodes {
        sponsorEntity {
          ... on User { login name avatarUrl(size: 120) url }
          ... on Organization { login name avatarUrl(size: 120) url }
        }
      }
    }
    followers(first: 6) {
      nodes { login name avatarUrl(size: 120) url }
    }
  }
}
"""


def fetch():
    body = json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        result = json.load(res)
    if result.get("errors"):
        raise SystemExit(result["errors"])
    return result["data"]["user"]


def people_table(people, size):
    lines = ["<table>"]
    for i in range(0, len(people), PER_ROW):
        lines.append("  <tr>")
        for p in people[i:i + PER_ROW]:
            name = html.escape(p["name"] or p["login"])
            url = html.escape(p["url"])
            avatar = html.escape(p["avatarUrl"])
            lines += [
                '    <td align="center" width="104">',
                f'      <a href="{url}"><img src="{avatar}" width="{size}" height="{size}" alt="{name}" /></a><br>',
                f'      <sub><a href="{url}"><b>{name}</b></a></sub>',
                "    </td>",
            ]
        lines.append("  </tr>")
    lines.append("</table>")
    return "\n".join(lines)


def replace_block(text, name, content):
    pattern = rf"(<!-- {name}:start -->).*?(<!-- {name}:end -->)"
    new, count = re.subn(pattern, lambda m: f"{m[1]}\n{content}\n{m[2]}", text, flags=re.S)
    if count != 1:
        raise SystemExit(f"{name} markers not found in {README}")
    return new


def main():
    user = fetch()
    sponsors = [s["sponsorEntity"] for s in user["sponsorshipsAsMaintainer"]["nodes"] if s["sponsorEntity"]]
    followers = user["followers"]["nodes"]

    with open(README, encoding="utf-8") as f:
        text = f.read()

    if sponsors:
        sponsor_block = people_table(sponsors, 64)
    else:
        sponsor_block = f"No sponsors yet. [Be the first one]({SPONSOR_URL})."
    follower_block = people_table(followers, 44) if followers else "Follow me and say hi!"

    text = replace_block(text, "sponsors", sponsor_block)
    text = replace_block(text, "followers", follower_block)

    with open(README, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


if __name__ == "__main__":
    main()
