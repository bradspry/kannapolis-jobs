"""Who's calling: every request these scrapers make says so, honestly (Brad, Dec. 8, 2026: no disguised clients).

    kannapolis-jobs/1.0 (<KDASH_CONTACT>)

KDASH_CONTACT is a line of contact text (a name, a site, an email) so a careers site's owner can reach the person
running this; it comes from the environment (the dashboard's "Refresh jobs" workflow passes its secret in). Without it
the identity is just "kannapolis-jobs/1.0". A site that turns this away isn't read: it's linked instead.
"""
import os

import requests
import requests.utils

CONTACT = " ".join(os.environ.get("KDASH_CONTACT", "").split())  # one line: no header injection
USER_AGENT = f"kannapolis-jobs/1.0 ({CONTACT})" if CONTACT else "kannapolis-jobs/1.0"
HEADERS = {"User-Agent": USER_AGENT}

# Plain requests calls that set no User-Agent of their own send this one instead of "python-requests/x.y".
requests.utils.default_user_agent = lambda name="kannapolis-jobs": USER_AGENT
