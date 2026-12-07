# Telltale landing page

Site: https://robotdad.github.io/telltale/

The landing page is buildless HTML, CSS and JavaScript in site/. Brand assets are
exact copies of the approved SVGs. It uses system fonts, no analytics, no cookies,
no third-party scripts and no model endpoint. The highlighted letter is explicitly
an illustration, not an inference result. Commands and agent prompts can be copied;
real text analysis happens only in the separately installed app.

## Preview

From the source checkout:

```bash
python -m http.server 8093 --bind 127.0.0.1 --directory site
```

Open http://127.0.0.1:8093. Check desktop/mobile layouts, navigation, illustration
toggle, all snippet tabs, clipboard feedback, keyboard tab navigation and caveats.
Keep links to the current model, quickstart, agent guide and results accurate.

## Publish and update

Use the reviewed source distribution checkout with its GitHub remote. Never use
the original private study repository or push its history. The public source
contains the site; the gh-pages branch contains only the static site files.

```bash
git subtree push --prefix site origin gh-pages
```

Configure GitHub Pages to deploy from gh-pages at /. site/.nojekyll keeps the
deployment a plain static site. Future pushes to that branch trigger a Pages build.
No additional workflow credential scope or custom Actions workflow is required.
This publishes only site/; it does not publish the repository's research documents,
source data, model weights or private app. Those have their own distribution paths.

Verify the final HTTPS page, relative CSS/JS/SVG assets, mobile view and links to
public GitHub/Hugging Face without authentication. Weights and app setup remain
separate from this informational page. Keep research-use caveats prominent and
do not claim calibrated authorship percentages or production-grade accuracy.
