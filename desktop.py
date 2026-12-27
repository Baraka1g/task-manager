import webview

from app import app

webview.create_window ("My Task Manager",app , width=1000, height=750)
webview.start(private_mode=False) #keeps your light/dark choice
