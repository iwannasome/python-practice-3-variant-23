"""HTTP-сервер на стандартном BaseHTTPRequestHandler."""

from __future__ import annotations

import json
import sqlite3
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import cast

from practice3.events import emit
from practice3.model import Model
from practice3.routes import RouteError, dispatch
from practice3.schema import ConflictError, MissingError

REQUIRED_HEADERS = (("Accept", "text/json"), ("Accept-Language", "ru"))
REQUEST_TIMEOUT = 1


class ApiServer(HTTPServer):
    """Store the process-local model on its typed HTTP server."""

    model: Model

    def get_request(self):
        """Bound reads on each accepted connection."""
        connection, address = super().get_request()
        connection.settimeout(REQUEST_TIMEOUT)
        return connection, address


class ApiHandler(BaseHTTPRequestHandler):
    """Проверять заголовки, маршрутизировать запрос и выдавать JSON."""

    def __getattr__(self, name):
        """Направить любой HTTP-метод через проверку заголовков."""
        if name.startswith("do_"):
            return self.handle_api
        return super().__getattribute__(name)

    def log_message(self, format, *args):
        """Не засорять stdout CLI стандартным HTTP-журналом."""

    def do_GET(self):
        """Обслужить чтение одной записи."""
        self.handle_api()

    def do_POST(self):
        """Обслужить выборку записей и построение отчёта."""
        self.handle_api()

    def do_PUT(self):
        """Обслужить создание участника или вычислительного задания."""
        self.handle_api()

    def do_DELETE(self):
        """Отклонить удаление после общей проверки заголовков."""
        self.handle_api()

    def handle_api(self):
        """Проверить заголовки в порядке таблицы и вызвать модель."""
        for name, expected in REQUIRED_HEADERS:
            if self.headers.get(name) != expected:
                self.send_json(
                    HTTPStatus.NOT_ACCEPTABLE,
                    {"error": f"Требуется {name}: {expected}"},
                )
                return
        try:
            result = dispatch(
                cast(ApiServer, self.server).model, self.command, self.path
            )
        except RouteError as error:
            self.send_json(error.status, {"error": str(error)})
        except MissingError as error:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": str(error)})
        except ConflictError as error:
            self.send_json(HTTPStatus.CONFLICT, {"error": str(error)})
        except (ValueError, TypeError, UnicodeError, OverflowError) as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
        except sqlite3.IntegrityError as error:
            self.send_json(HTTPStatus.CONFLICT, {"error": str(error)})
        except sqlite3.Error as error:
            emit("database_error", error_type=type(error).__name__)
            self.send_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {"error": "Database unavailable"},
            )
        else:
            self.send_json(HTTPStatus.OK, result)

    def send_json(self, status, value):
        """Отправить UTF-8 JSON с точной длиной тела в байтах."""
        body = json.dumps(value, ensure_ascii=True, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


def make_server(model, host="127.0.0.1", port=8026):
    """Создать однопоточный сервер с общей моделью и её хранилищем."""
    server = ApiServer((host, port), ApiHandler)
    server.model = model
    return server
