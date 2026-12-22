Documentation
=============

The source is docs/source (reStructuredText), built with Sphinx and the Furo theme.
Online: https://sistemicorp.github.io/scripts/build/html/index.html


Build locally
-------------

Python 3.12 or later, from the docs folder:

   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   make html SPHINXBUILD=.venv/bin/sphinx-build

Open _build/html/index.html.  The _build folder is not committed.

The build fails on any warning, for example a broken :ref: link.

Don't use the contents directive.  Furo has its own list of the page's sections, and shows an
error on the page instead.


Publish
-------

.github/workflows/docs.yml builds the docs for each pull request, and publishes them to
GitHub Pages for each push to master.  Only the source is committed.

The pages are published under build/html/, because settings.json, jigs.json, the Prism
Assistant and other repos link to that path.  Do not change it.

The repo setting Settings > Pages > Source must be "GitHub Actions".
