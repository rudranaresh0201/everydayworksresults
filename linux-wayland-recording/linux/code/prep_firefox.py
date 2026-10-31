#!/usr/bin/python3
"""A throwaway Firefox profile with one fake saved address, so real address autofill can run. Lives where the snap can read it. Removed by cleanup_all.sh."""
import json, os, time
import shutil
P = os.path.expanduser("~/snap/firefox/common/wlr-profile"); shutil.rmtree(P, ignore_errors=True); os.makedirs(P, exist_ok=True)
open(f"{P}/user.js", "w").write('''user_pref("browser.aboutwelcome.enabled", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("extensions.formautofill.addresses.supported", "on");
user_pref("extensions.formautofill.addresses.enabled", true);
user_pref("extensions.formautofill.heuristics.enabled", true);
user_pref("browser.search.region", "US");
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.startup.couldRestoreSession.count", -1);
user_pref("accessibility.force_disabled", 0);
''')
now = int(time.time() * 1000)
json.dump({"version": 1, "addresses": [{"guid": "wlrfakeaddress", "version": 1, "timeCreated": now, "timeLastModified": now, "timeLastUsed": now, "timesUsed": 1,
  "given-name": "Testa", "family-name": "Person", "name": "Testa Person", "street-address": "1 Fake Street", "address-level2": "Faketown", "address-level1": "CA", "postal-code": "90210", "country": "US", "country-name": "United States"}], "creditCards": []},
  open(f"{P}/autofill-profiles.json", "w"))
print("profile ready")
