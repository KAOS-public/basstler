"""
The files and directories the plan site names.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import (
    INSTALLED_PACKAGE,
    ActionsWorkflowFile,
    PathEnumeration,
    ProjectFile,
    ProjectLocation,
    ShippedPath,
    WorkflowLocation,
)
from basstler.recommender.locations import RecommenderProjectLocation


class SiteTemplate(PathEnumeration):
    """
    The templates the plan site's pages and stylesheet are rendered from.
    """

    STYLESHEET = INSTALLED_PACKAGE.shipped(path=ShippedPath.TEMPLATES / "site.css")
    """
    The one stylesheet every page of the site links.
    """

    LAYOUT = INSTALLED_PACKAGE.shipped(path=ShippedPath.TEMPLATES / "site_layout.html")
    """
    The document every page of the site fills in.
    """

    PARTS = INSTALLED_PACKAGE.shipped(path=ShippedPath.TEMPLATES / "site_parts.html")
    """
    The markup the site's pages share: progress cards, the health banner, dependency
    chips and action buttons.
    """

    HUB = INSTALLED_PACKAGE.shipped(path=ShippedPath.TEMPLATES / "hub.html")
    """
    The hub: a card per repository.
    """

    REPOSITORY_INDEX = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_index.html"
    )
    """
    One repository's index: a card per plan.
    """

    RANKING_PARTS = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_ranking_parts.html"
    )
    """
    The hub's view of the ranking of what to work on next: the day's tasks, the ranked
    list by kind, the items held by a blocker and the work waiting on someone else.
    """

    RANKING_SCRIPT = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_ranking.js"
    )
    """
    The hub's script that switches its tabs and keeps its ranking current.
    """

    PRIVATE_DAY_PARTS = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_private_day_parts.html"
    )
    """
    The owner's own day: tasks in a few words, each with one action.
    """

    REVIEW_PARTS = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_review_parts.html"
    )
    """
    The button reviewing an open pull request, and what it unfolds.
    """

    PRIVATE_TODAY = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "private_today.html"
    )
    """
    The day alone, which the local server sends once it chose it again.
    """

    PRIVATE_ANSWERS = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "private_answers.html"
    )
    """
    What the local server adds to the hub page where it keeps the owner's answers: the
    form each is posted with, and the answers that hold already.
    """

    PRIVATE_DAY_SCRIPT = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_private_day.js"
    )
    """
    The script that copies what a session is told and says where to paste it.
    """

    PRIVATE_ANSWERS_SCRIPT = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_private_answers.js"
    )
    """
    The script that sends what the owner answers and shows one line in its place.
    """

    PRIVATE_PAGE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_private_page.html"
    )
    """
    The owner's own day as one file, which no site holds.
    """

    COPY_COMMAND_SCRIPT = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_copy_command.js"
    )
    """
    The script that copies a command to the clipboard and says whether it did.
    """

    PLAN = INSTALLED_PACKAGE.shipped(path=ShippedPath.TEMPLATES / "site_plan.html")
    """
    One plan's page: a column per wave, a card per item.
    """

    PLAN_SCRIPT = INSTALLED_PACKAGE.shipped(path=ShippedPath.TEMPLATES / "site_plan.js")
    """
    A plan page's behaviour: copying an item's commands, choosing a model, revealing an
    item.
    """

    LIVE_STATE_SCRIPT = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_live_state.js"
    )
    """
    The script every site page reads a pull request's live state from GitHub's answer
    with, and re-checks with when the tab is shown again.
    """

    LIVE_PROGRESS_SCRIPT = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_live_progress.js"
    )
    """
    The hub's and repository indexes' script that recounts every progress card from
    each repository's pull request listing.
    """

    PLAN_PULL_REQUEST_RECHECK_SCRIPT = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_plan_pull_request_recheck.js"
    )
    """
    The plan page's script that reads every pull request's state from GitHub in the
    browser, and shows when the page was last refreshed.
    """

    PLAN_ITEM_RECORDS_SCRIPT = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "site_plan_item_records.js"
    )
    """
    The plan page's script that re-reads its items' records and shows each changed
    status and pull request.
    """

    LOCAL_BUILD_STATUS = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "local_build_status.html"
    )
    """
    The build's status every locally served page shows in its top right corner: when
    the site was built, and the Refresh button that builds it anew.
    """

    LOCAL_BUILD_RELOAD_SCRIPT = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "local_build_reload.js"
    )
    """
    The script of a locally served page served while the site rebuilds, which reloads
    the page once the rebuild finishes and shows why when it failed.
    """

    LOCAL_BUILD_PROGRESS = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "local_build_progress.html"
    )
    """
    How far the running build is, which a locally served page reads again and again.
    """

    LOCAL_FIRST_PAGE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "local_first_page.html"
    )
    """
    The page served while there is no build to serve yet.
    """

    USER_SERVICE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "plan_site_user_service.service"
    )
    """
    The systemd user unit that keeps the locally served site running.
    """

    LAUNCHER = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "plan_site_launcher.desktop"
    )
    """
    The desktop entry that opens the locally served site in the browser.
    """

    LOGON_TASK = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "plan_site_logon_task.xml"
    )
    """
    The Task Scheduler task that keeps the locally served site running on Windows.
    """

    END_LOGON_TASK = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "plan_site_end_logon_task.ps1"
    )
    """
    The PowerShell script ending a running task together with every process it started.
    """

    START_MENU_SHORTCUT = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "plan_site_start_menu_shortcut.url"
    )
    """
    The Internet shortcut that opens the locally served site in the browser on Windows.
    """

    REPOSITORIES_WITH_PLANS = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "repositories_with_plans.graphql"
    )
    """
    The query listing the repositories the viewer owns or collaborates on, and whether
    their notes hold plans.
    """

    VIEWER_ORGANIZATIONS = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "viewer_organizations.graphql"
    )
    """
    The query listing the organizations the viewer is a member of.
    """

    ORGANIZATION_REPOSITORIES_WITH_PLANS = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "organization_repositories_with_plans.graphql"
    )
    """
    The query listing an organization's repositories, and whether their notes hold plans.
    """


class UserServiceLocation(PathEnumeration):
    """
    Where systemd reads a user's units from, relative to their configuration directory.
    """

    UNIT_DIRECTORY = Path("systemd") / "user"
    """
    The directory holding the user's units.
    """

    PLAN_SITE_UNIT = Path("basstler-plan-site.service")
    """
    The unit that serves the plan site.
    """


class LogonTaskLocation(PathEnumeration):
    """
    Where the Windows service keeps its files, relative to the user's configuration
    directory.
    """

    DIRECTORY = Path("basstler") / "plan-site"
    """
    The directory holding the service's files.
    """

    DEFINITION = Path("basstler-plan-site.xml")
    """
    The task as the Task Scheduler registers it, named as the task is.
    """

    RECORD = Path("installed-service.json")
    """
    The command and release the registered task was installed with.
    """


class BasstlerHomeLocation(PathEnumeration):
    """
    What basstler installs for the user, relative to its home directory.
    """

    SERVICE_ENVIRONMENT = Path("environments") / "plan-site"
    """
    The environment the local site's service runs, kept apart from every project's.
    """

    INSTALLED_UV = Path("uv") / "bin"
    """
    The directory holding the ``uv`` installed where none was on ``PATH``.
    """


class EnvironmentInterpreterLocation(PathEnumeration):
    """
    Where a virtual environment keeps its interpreter, relative to its directory.
    """

    WINDOWS = Path("Scripts") / "python.exe"
    """
    On Windows.
    """

    POSIX = Path("bin") / "python"
    """
    Everywhere else.
    """


class LauncherLocation(PathEnumeration):
    """
    Where the desktop reads a user's launchers from, relative to their data directory,
    or on Windows to their roaming application data.
    """

    START_MENU_PROGRAMS = Path("Microsoft") / "Windows" / "Start Menu" / "Programs"
    """
    The directory holding the shortcuts the user's own Start Menu lists.
    """

    APPLICATIONS = Path("applications")
    """
    The directory holding the user's own desktop entries.
    """

    PLAN_SITE_ENTRY = Path("basstler-plans.desktop")
    """
    The desktop entry that opens the locally served plan site.
    """


class LocalBuildLocation(PathEnumeration):
    """
    Where the locally served site keeps its builds across restarts.
    """

    BUILDS = Path("basstler") / "plan-site"
    """
    The directory, under the user's cache directory, holding one directory per port.
    """

    RECORDED_BUILD = Path("current-build.json")
    """
    The record of the build to serve, inside a port's directory.
    """

    UNFINISHED_RECORD = Path("current-build.json.partial")
    """
    The new record while it is written, which then replaces :attr:`RECORDED_BUILD`.
    """


class PrivateFolderLocation(PathEnumeration):
    """
    What the plan site keeps in the owner's private folder beside the owner's own files,
    relative to it.
    """

    FETCHED_REPOSITORIES = Path("fetched-repositories")
    """
    A copy of each repository looked at, so that the next look only fetches what is new.
    """

    PRIORITY_POLICY = Path(RecommenderProjectLocation.PRIORITY_POLICY.name)
    """
    The owner's own priority policy, used in place of the registry's.
    """

    HUB_PAGE = Path("hub-page")
    """
    What the owner's own day on the hub page is made of.
    """

    DAILY_LIST = HUB_PAGE / "list.json"
    """
    The day's list.
    """

    DAY = HUB_PAGE / "day.json"
    """
    The day as the page shows it.
    """

    REPLACED_DAY = HUB_PAGE / "replaced-day.json"
    """
    The day before it, whose buttons work until every page showing them is loaded again.
    """

    DAY_LOCK = HUB_PAGE / "day.lock"
    """
    Held by who puts another day in place of the one shown.
    """

    REGISTRY_POLICY = HUB_PAGE / "registry-priorities.yaml"
    """
    The registry's priority policy as the last morning used it.
    """

    PAGE_DOCUMENTS = HUB_PAGE / "documents"
    """
    The questions asked there and the answers given, laid out as a copy of the owner's
    other page is.
    """

    REFRESHED_DAY = HUB_PAGE / "refreshed"
    """
    What the last Refresh made its list from, which the day is chosen from again after
    an answer.
    """


class RefreshedDayLocation(PathEnumeration):
    """
    What :attr:`PrivateFolderLocation.REFRESHED_DAY` holds, relative to it.
    """

    MOMENT = Path("moment.json")
    """
    When that Refresh ran.
    """

    RECOMMENDATIONS = Path("recommendations.json")
    """
    The ranking its list was made from.
    """

    PRIORITY_POLICY = Path(RecommenderProjectLocation.PRIORITY_POLICY.name)
    """
    The priority policy it used.
    """

    PRIVATE_FOLDER = Path("private-folder")
    """
    The private folder as it was then, its list among it.
    """

    LISTS = Path("lists")
    """
    The list of every state of the answers seen since, so that no list is chosen twice.
    """


class SiteWorkflowLocation(ActionsWorkflowFile):
    """
    The workflows that build the plan site.
    """

    PLAN_SITE_BUILD = WorkflowLocation.DIRECTORY / "plan-site-build.yml"
    """
    basstler's reusable workflow that builds and deploys the plan site.
    """

    PLAN_SITE_DISPATCH = WorkflowLocation.DIRECTORY / "plan-site-dispatch.yml"
    """
    The workflow on a notes branch that starts :attr:`~basstler.locations.WorkflowLocation.PLAN_SITE` on every push to it.
    """

    PLAN_SITE_MERGE = WorkflowLocation.DIRECTORY / "plan-site-merge.yml"
    """
    The workflow an earlier release put on a notes repository's default branch to start
    :attr:`~basstler.locations.WorkflowLocation.PLAN_SITE` whenever a pull request
    changed state, which is now removed.
    """


class SiteProjectLocation(ProjectFile):
    """
    The plan site's files on the personal-notes branch.
    """

    PLAN_HUB = ProjectLocation.PLANS / "_hub.yaml"
    """
    The plan hub file: the site's address and every repository it publishes.

    Mirrors ``PLAN_HUB_PATH`` in ``resolve-personal-notes-config.sh``.
    """
