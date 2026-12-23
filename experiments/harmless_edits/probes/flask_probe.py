"""
Runs a small flask application and calls flask's helpers, printing what comes back.
"""

from __future__ import annotations

import os
import tempfile
from datetime import date, timedelta
from pathlib import Path

import flask
from flask import Blueprint, Flask, helpers, json, signals
from flask.debughelpers import DebugFilesKeyError, explain_template_loading_attempts

root = Path(tempfile.mkdtemp())
(root / "static").mkdir()
(root / "templates").mkdir()
(root / "static" / "a.txt").write_text("static text")
(root / "templates" / "t.html").write_text(
    "{{ x }}|{{ g.y }}|{{ 'q'|shout }}|{{ n() }}"
)
app = Flask("probe", root_path=str(root), instance_path=str(root / "i"))
app.secret_key = "k"
api = Blueprint("api", "probe", url_prefix="/api", root_path=str(root))
events: list[str] = []


def shown(call, *arguments, **named):
    """
    Print the result or the error of a call.
    """
    try:
        result = call(*arguments, **named)
        print(getattr(call, "__name__", "call"), repr(result).replace(str(root), "R"))
    except Exception as error:
        text = f"{type(error).__name__} {error}".replace(str(root), "R")
        print(getattr(call, "__name__", "call"), text)


@app.template_filter("shout")
def shout(value):
    return value.upper()


@app.template_global()
def n():
    return 5


@app.template_test()
def odd(value):
    return value % 2 == 1


@app.route("/t")
def template():
    flask.g.y = "gy"
    return flask.render_template("t.html", x="<x>")


@app.get("/stream")
def stream():
    return flask.Response(flask.stream_template_string("{{ a }}-{{ x }}", x=2))


@app.get("/context")
def context():
    @helpers.stream_with_context
    def parts():
        yield flask.request.args["a"]

    return flask.Response(parts())


@app.route("/flash", methods=["GET", "POST"])
def flash():
    flask.flash("one")
    flask.flash("two", "error")
    both = helpers.get_flashed_messages(with_categories=True)
    return {"m": both, "e": helpers.get_flashed_messages(category_filter=["error"])}


@app.get("/json/<int:number>")
def json_view(number):
    return flask.jsonify(number=number, day=date(2020, 1, 2), b=True)


@app.get("/file")
def file():
    return helpers.send_from_directory("static", "a.txt", as_attachment=True)


@app.get("/abort/<int:code>")
def aborted(code):
    helpers.abort(code)


@app.errorhandler(404)
def missing(error):
    return f"missing {error.code}", 404


@app.errorhandler(ValueError)
def value_error(error):
    return f"value {error}", 500


@app.get("/raise")
def raises():
    raise ValueError("v")


@app.get("/none")
def none():
    return None


@app.get("/tuple")
def with_headers():
    return "body", 201, {"X-A": "1"}


@app.before_request
def before():
    events.append(f"before {flask.request.endpoint}")


@app.after_request
def after(response):
    response.headers["X-After"] = "yes"
    return response


@app.teardown_request
def teardown(error):
    events.append(f"teardown {type(error).__name__}")


@app.context_processor
def processor():
    return {"a": "processed"}


@app.url_defaults
def defaults(endpoint, values):
    if endpoint == "json_view":
        values.setdefault("number", 9)


@api.route("/item", endpoint="item")
def item():
    return helpers.url_for(".item", q=1) + " " + flask.request.blueprint


@api.before_request
def api_before():
    events.append("api before")


@api.app_errorhandler(403)
def forbidden(error):
    return "no", 403


app.register_blueprint(api)
app.register_blueprint(api, name="second", url_prefix="/second")
client = app.test_client()
for path in (
    "/t",
    "/stream",
    "/context?a=1",
    "/flash",
    "/json/3",
    "/file",
    "/abort/404",
    "/abort/403",
    "/abort/500",
    "/raise",
    "/none",
    "/tuple",
    "/api/item",
    "/second/item",
    "/static/a.txt",
    "/nowhere",
):
    try:
        answer = client.get(path)
        kept = {
            key: value
            for key, value in answer.headers.items()
            if key not in {"Date", "Last-Modified", "ETag", "Set-Cookie"}
        }
        print(path, answer.status_code, answer.get_data(as_text=True)[:200], kept)
        answer.close()
    except Exception as error:
        print(path, type(error).__name__, str(error)[:200])
print(events)
print(
    sorted(
        (str(rule), rule.endpoint, sorted(rule.methods))
        for rule in app.url_map.iter_rules()
    )
)
for value in ("1", "0", "false", "no", "", None, "yes"):
    os.environ.pop("FLASK_DEBUG", None)
    os.environ.pop("FLASK_SKIP_DOTENV", None)
    if value is not None:
        os.environ["FLASK_DEBUG"] = os.environ["FLASK_SKIP_DOTENV"] = value
    shown(helpers.get_debug_flag)
    shown(helpers.get_load_dotenv)
    shown(helpers.get_load_dotenv, False)
os.environ.pop("FLASK_DEBUG") if "FLASK_DEBUG" in os.environ else None
shown(helpers.get_root_path, "json")
shown(helpers.get_root_path, "no_such_module_anywhere") if False else None
shown(helpers._split_blueprint_path, "a.b.c")
shown(app.url_for, "json_view", number=4, _external=True, _scheme="https", _anchor="z")
shown(app.make_response, None)
shown(app.select_jinja_autoescape, "a.html")
shown(app.select_jinja_autoescape, "a.txt")
shown(app.select_jinja_autoescape, None)
shown(app.auto_find_instance_path)
shown(app.trap_http_exception, ValueError("a"))
shown(app.redirect, "/x", 303)
shown(app.add_url_rule, "/late", "late", lambda: "x")
shown(app.register_error_handler, 1000, missing)
shown(app.register_error_handler, "a", missing)
shown(app.register_error_handler, KeyError("a"), missing)
shown(lambda: app.jinja_env.from_string("{{ 3 is odd }}").render())
shown(lambda: sorted(app.jinja_env.globals))
shown(lambda: (app.has_static_folder, app.static_folder, app.static_url_path, app.name))
shown(lambda: app.jinja_env.list_templates())
shown(Flask, "p2", static_folder=None, root_path="/r")
shown(
    lambda: (
        Flask(
            "p3", static_folder="s/", static_url_path="/u/", root_path="/r"
        ).static_folder
    )
)
shown(lambda: Flask("p4", static_folder="s", root_path="/r").static_url_path)
shown(lambda: Flask("p5", instance_path="relative"))
shown(lambda: Blueprint("a.b", "x"))
shown(lambda: Flask("p6", root_path="/r").iter_blueprints())
with app.app_context():
    shown(json.dumps, {"b": 1, "a": timedelta(1).days})
    shown(json.loads, "[1, 2]")
    shown(json.jsonify, 1, 2)
    shown(json.jsonify, 1, a=2)
    shown(helpers.get_template_attribute, "t.html", "nothing")
    shown(flask.render_template_string, "{{ a }}{{ b }}", b=2)
    shown(helpers.url_for, "json_view", number=1)
    shown(helpers.redirect, "/there")
shown(helpers.url_for, "json_view")
with app.test_request_context("/x", method="POST", data={"f": "name"}):
    shown(lambda: str(DebugFilesKeyError(flask.request, "f")))
    shown(helpers.make_response, "a", 202)
    shown(helpers.make_response)
    explain_template_loading_attempts(app, "nothing.html", [])
shown(lambda: signals.template_rendered)
shown(json.dumps, {"b": 1, "a": 2})
