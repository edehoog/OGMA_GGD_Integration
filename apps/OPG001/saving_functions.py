######################################################################################################################
"""
saving_functions.py

stores all functions used for saving graph meta data and dashboard meta data
"""
######################################################################################################################

# External Packages
import os
import json
import pyodbc

# Internal Packages
import config

# Contents:
#   SAVING FUNCTIONS
#       - save_layout_state()
#       - save_dashboard_state()
#       - get_dashboard_attributes()
#       - load_saved_graphs()
#       - load_saved_dashboards()
#       - save_layout_to_file()
#       - save_layout_to_db
#       - save_dashboard_to_file()
#       - delete_layout()
#       - delete_dashboard()


# dict to save all of the saved graphs
saved_layouts = {}

# dict to save all of the saved dashboards
saved_dashboards = {}


# maps the name of the graph to the attributes you want to store
def save_layout_state(name, attributes):
    """
    :param attributes: meta data that defines the unique layout to be saved
    :param name: the title of the layout (graph title)
    """
    if attributes:
        saved_layouts[name] = attributes


# maps the name of the dashboard to the dashboard attributes you want to store
def save_dashboard_state(name, attributes):
    """
    :param attributes: list of all of the attributes that defines the unique layout to be saved
    :param name: the title of the layout (graph title)
    """
    if attributes:
        saved_dashboards[name] = attributes


# maps the tile with its attributes
def get_dashboard_attributes(elements_to_save):
    """
    :param elements_to_save: list storing all of the meta data for each tile in the dashboard
    :return: returns a dictionary with the meta data for each tile in the dashboard
    """
    if len(elements_to_save) == 1:
        attributes = {'tile-0': elements_to_save[0],
                      'tile-1': None,
                      'tile-2': None,
                      'tile-3': None}

    elif len(elements_to_save) == 2:
        attributes = {'tile-0': elements_to_save[0],
                      'tile-1': elements_to_save[1],
                      'tile-2': None,
                      'tile-3': None}

    elif len(elements_to_save) == 3:
        attributes = {'tile-0': elements_to_save[0],
                      'tile-1': elements_to_save[1],
                      'tile-2': elements_to_save[2],
                      'tile-3': None}

    else:
        attributes = {'tile-0': elements_to_save[0],
                      'tile-1': elements_to_save[1],
                      'tile-2': elements_to_save[2],
                      'tile-3': elements_to_save[3]
                      }

    return attributes


# loads the saved graphs into a dictionary
def load_saved_graphs():
    """
    loads the saved layouts into the saved_layouts dictionary upon dashboard startup
    """
    if os.stat('apps/OPG001/saved_layouts.json').st_size != 0:
        with open('apps/OPG001/saved_layouts.json') as json_file:
            saved_graphs_temp = json.load(json_file)
            for key in saved_graphs_temp:
                save_layout_state(key, saved_graphs_temp[key])
        json_file.close()


load_saved_graphs()


# loads the saved graphs into a dictionary
def load_saved_dashboards():
    """
    loads the saved dashboards into the saved_dashboards dictionary upon dashboard startup
    """
    if os.stat('apps/OPG001/saved_dashboards.json').st_size != 0:
        with open('apps/OPG001/saved_dashboards.json') as json_file:
            saved_dashboards_temp = json.load(json_file)
            for key in saved_dashboards_temp:
                save_dashboard_state(key, saved_dashboards_temp[key])
        json_file.close()


load_saved_dashboards()


# saves the tiles meta data to the saved layouts file
def save_layout_to_file(layouts):
    """
    saves the layouts to the json file
    :param layouts: the dictionary containing all of the saved layouts
    """
    j = json.dumps(layouts, sort_keys=True)
    print('j {}'.format(j))
    if j:
        with open('apps/OPG001/saved_layouts.json', 'w') as file:
            file.write(j)
            file.close()


def save_layout_to_db(graph_title):
    if config.CONNECTION_STRING is None:
        return

    conn = pyodbc.connect(
        'DRIVER={SQL Server};SERVER=PANDA\\DEV_COLLATION_01;DATABASE=OPEN_Dev_NB;Trusted_Connection=yes',
        autocommit=True);
    j = json.dumps(saved_layouts[graph_title], sort_keys=True)
    report_name = 'Report_Ext_' + graph_title.replace(' ', '_')

    query = """\
    declare @p_parent_char_id int
    declare @p_result_status varchar(255)
    exec dbo.opp_char_ancestors_popt2 {}, \'{}\', 1, \'{}\', \'{}\', @p_parent_char_id output, @p_result_status output
    select @p_parent_char_id as parent_char_id, @p_result_status as result_status
    """.format(297509564,
               'Create',
               'LocalSystemChar|System||SystemChar|Templates||Templates|TemplatesReportDesigner||TemplatesReportDesigner|CustomReports||CustomReports|' + report_name + '||',
               'PYTHON_DASH')

    cursor = conn.cursor()
    cursor.execute(query)

    results = cursor.fetchone()

    # ignore result status for now

    parent_char_id = results.parent_char_id

    query = """\
    declare @p_char_id int
    declare @p_result_status varchar(255)
    exec dbo.opp_create_char {}, @p_char_id output, {}, null, null, 1, null, 1,
    \'{}\', \'{}\', null, \'{}\', \'{}\', null, null, null, null, null, null, null, null, null, null, null, \'{}\',
    @p_result_status output
    select @p_char_id as char_id, @p_result_status as result_status
    """.format(297509564, parent_char_id, report_name, 'layoutFile', 'Dash', report_name + '.xml', 'PYTHON_DASH')

    cursor.execute(query)

    results = cursor.fetchone()

    # ignore result status for now

    char_id = results.char_id

    query = """\
    declare @p_result_status varchar(255)
    exec dbo.opp_addgeteditdeletefind_clob {}, \'Add\', {}, \'{}\', \'application/json\', \'{}\', null, null, null, null, null, null,
    @p_result_status output
    select @p_result_status as result_status
    """.format(297509564, char_id, report_name + '.xml', j)

    cursor.execute(query)

    results = cursor.fetchone()

    # ignore result status for now

    cursor.close()
    del cursor


# saves the dashboards meta data to the saved layouts file
def save_dashboard_to_file(dashboard):
    """
    saves the dashboards to the json file
    :param dashboard: the dictionary containing all of the saved dashboards
    """
    j = json.dumps(dashboard, sort_keys=True)
    with open('apps/OPG001/saved_dashboards.json', 'w') as file:
        file.write(j)
        file.close()


#  function for deleting line from text file
def delete_layout(key, layouts):
    """
    removes selected layouts from the json file
    :param key: the title of the graph, this is the key in the dictionary of saved layouts
    :param layouts: the dictionary containing all of the saved layouts
    """
    if os.stat('apps/OPG001/saved_layouts.json').st_size != 0:
        with open('apps/OPG001/saved_layouts.json', 'r') as file:
            saved_graphs_temp = json.load(file)
            del saved_graphs_temp[key]
            del layouts[key]
            file.close()
        with open('apps/OPG001/saved_layouts.json', 'w') as file:
            j = json.dumps(saved_graphs_temp, sort_keys=True)
            file.write(j)
            file.close()


#  function for deleting line from text file
def delete_dashboard(key, dashboards):
    """
    removes selected dashboard from the json file
    :param key: the title of the dashboard, this is the key in the dictionary of saved dashboards
    :param dashboards: the dictionary containing all of the saved dashboards
    """
    if os.stat('apps/OPG001/saved_dashboards.json').st_size != 0:
        with open('apps/OPG001/saved_dashboards.json', 'r') as file:
            saved_dashboards_temp = json.load(file)
            del saved_dashboards_temp[key]
            del dashboards[key]
            file.close()
        with open('apps/OPG001/saved_dashboards.json', 'w') as file:
            j = json.dumps(saved_dashboards_temp, sort_keys=True)
            file.write(j)
            file.close()
