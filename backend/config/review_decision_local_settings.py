"""Local WF-02 decision profile with account-status writes and SMTP disabled."""

import os

from .review_local_settings import *  # noqa: F401,F403 -- inherits the loopback and explicit local guards

ROOT_URLCONF = "config.review_decision_local_urls"

# Keep account management reads available while omitting its status-write routes.
WORKSPACE_REGISTRATION_REVIEW_LIST_ENABLED = True
WORKSPACE_ACCOUNT_DIRECTORY_ENABLED = True
WORKSPACE_ACCOUNT_STATUS_ENABLED = False
# 25 Nov 2026: assisted email recovery (operator + public step) stays OFF until the owner activates it
# (owner decision 25 Nov 2026). Activation also needs the accounts.school_accounts.assist_recovery
# permission provisioned and granted through governance.
WORKSPACE_ASSISTED_RECOVERY_ENABLED = False

# MT-03 (owner-authorized local activation, 3 Dec 2026): mount the isolated Access Control Management routes
# (WF-03.01 School Admin assignment, WF-03.02 role permissions, WF-03.03/03.04 account overrides and MT-03) in
# this loopback profile ONLY when the launcher sets this exact process-only marker. Each route keeps its own
# default-OFF gate (review_local_settings) and server-side authorization; config.urls never mounts them.
WORKSPACE_LOCAL_ACCESS_CONTROL_ROUTES = (
    os.environ.get("CTUG_ACCESS_CONTROL_LOCAL_ROUTES_ACK") == "LOCAL_MT03_WF0301_WF0304"
)
