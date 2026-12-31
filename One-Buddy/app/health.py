"""Gesundheitsprüfung für Docker."""
import urllib.request

urllib.request.urlopen("http://127.0.0.1:8080/api/v1/status", timeout=4)
