######################################################################################################################
"""
app.py

initializes the app's: server, metadata and external stylesheets
"""
######################################################################################################################

# External Packages
# import dash
import app
# from apps.OPG001.data import LANGUAGE
from apps.OPG001.layouts import get_layout
# from apps.OPG001.data import DATA_SETS

# ***********************************************APP INITIATION*******************************************************

# external_stylesheets = ["https://cdnjs.cloudflare.com/ajax/libs/font-awesome/4.7.0/css/font-awesome.min.css"]
# external_scripts = ["https://cdn.plot.ly/plotly-locale-fr-latest.js"]

# app = dash.Dash(__name__, meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1.0"}],
#                 external_stylesheets=external_stylesheets, external_scripts=external_scripts,
#                 assets_ignore='French Details.css' if LANGUAGE == 'en' else '')
# server = app.server
app = app.get_app('OPG001/')
app.layout = get_layout()

# We import callbacks after setting the layout to avoid callback exception errors w/o suppressing
import apps.OPG001.user_interface_callbacks
import apps.OPG001.functionality_callbacks
import apps.OPG001.saving_loading_callbacks

# ****************************************************CHECKLIST*******************************************************

# TODO list
# 1) compress/reduce the number of triggers (move date picker trigger -> global layout?)
# 2) french: time x-axis label, graph subtitles/titles, etc.
# 3) variable hierarchy selection
# 4) datepicker secondary up/down arrows can index years (possible?)
# 5) remove redundant/unnecessary divs, id's, etc.
# 6) table disappear/reappear
# 7) table does not appear if data not specified/not found (add placeholder table with only column names?)
# 7) create tiles with highlighted backgrounds
# 8) deleting an unlinked tile -> highlighting linked tiles only highlights the linked tile beside it at the beginning
# 9) remove being able to create untitled tiles/dashboards
# 10) print choice ... callback/hierarchy functions still use specific dropdown value (which never exists)
# 11) graph menus have wrong parameter names (y and measure value)
# 12) clean/proofread dashboard saving/loading callbacks - add functions and improve readability
# 13) print saved tile/dashboard layouts on separate lines in the files to improve readability
# 14) layouts nav button changes size on hover
# 15) pressing DATA update prevented if menu is already open, and similar preventable updates for modified callbacks
# 16) delete initialization of confirm-delete-button n_clicks and use None instead
# 17) changing graph type resets selected graphed variables
# 18) stop saving hierarchy button path children, instead save nid strings and construct the buttons during the load
# x) GENERAL PROOFREAD/CLEAN/DOCUMENTATION AFTER ALL ^^^^
