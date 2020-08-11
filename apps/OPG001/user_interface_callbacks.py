######################################################################################################################
"""
user_interface_callbacks.py

stores all callbacks for the user interface
"""
######################################################################################################################

# External Packages
import dash
import dash_html_components as html
import dash_core_components as dcc
import copy
from dash.dependencies import Input, Output, State, ALL, MATCH
from dash.exceptions import PreventUpdate
from re import search
from dash import no_update
from urllib.parse import parse_qsl

# Internal Packages
from apps.OPG001.layouts import get_line_graph_menu, get_bar_graph_menu, get_scatter_graph_menu, get_table_graph_menu, \
    get_tile_layout, change_index, get_data_menu, get_box_plot_menu, get_default_tab_content, shift_value_down, \
    get_layout_dashboard, get_layout_graph
from apps.OPG001.app import app
from apps.OPG001.data import VIEW_CONTENT_HIDE, VIEW_CONTENT_SHOW, CUSTOMIZE_CONTENT_HIDE, CUSTOMIZE_CONTENT_SHOW, \
    DATA_CONTENT_HIDE, DATA_CONTENT_SHOW, get_label, LAYOUT_CONTENT_SHOW, \
    LAYOUT_CONTENT_HIDE, X_AXIS_OPTIONS, LOADED_DFS

from apps.OPG001.saving_functions import saved_layouts, delete_layout, save_layout_state, save_layout_to_file, \
    save_layout_to_db, saved_dashboards, save_dashboard_state, save_dashboard_to_file, delete_dashboard, \
    get_dashboard_attributes


# Contents:
#   MAIN LAYOUT
#       - _new_and_delete()
#       - _unlock_new_button()
#   TILE LAYOUT
#       - _switch_tile_tab()
#   CUSTOMIZE TAB
#       - _update_graph_menu()
#   DATA SIDE-MENU
#       - _change_link()
#       - _clear_and_copy_data_menu()
#       - _show_data_menu()
#       - _highlight_slaved_tiles()


# *************************************************MAIN LAYOUT********************************************************

# determine layout on callback
# https://community.plotly.com/t/dash-on-multi-page-site-app-route-flask-to-dash/4582/11
@app.callback(Output('page-content', 'children'),
              [Input('url', 'href')],
              [State('url', 'pathname'), State('url', 'search')])
def generate_layout(href, pathname, query_string):
    # print('HREF:', href)
    # print('PATHAME:', pathname)
    # print('SEARCH:', query_string)

    if not query_string:
        query_string = '?'

    query_params = dict(parse_qsl(query_string.strip('?')))

    if 'rdID' in query_params and query_params['rdID']:
        return [get_layout_graph()]
    else:
        return [get_layout_dashboard()]


# NEW and DELETE button functionality
@app.callback(
    [Output('div-body', 'children'),
     Output('button-new-wrapper', 'children'),
     Output('tile-closed-trigger', 'data-'),
     Output('num-tiles-2', 'data-num-tiles')],
    [Input('button-new', 'n_clicks'),
     Input({'type': 'tile-close', 'index': ALL}, 'n_clicks')],
    [State({'type': 'tile', 'index': ALL}, 'children'),
     State('num-tiles', 'data-num-tiles'),
     State('button-new', 'disabled')]
)
def _new_and_delete(new_clicks, _close_clicks, input_tiles, num_tiles, new_disabled):
    """
    :param new_clicks: Detects user clicking 'NEW' button in master navigation bar and encodes the number of tiles to
    display
    :param _close_clicks: Detects user clicking close ('x') button in top right of tile
    :param input_tiles: State of all currently existing tiles
    :return: Layout of tiles for the main body, a new NEW button whose n_clicks data encodes the number of tiles to
    display, and updates the tile-closed-trigger div with the index of the deleted tile
    """

    # if NEW callback chain has not been completed and NEW button enabled, prevent update
    if new_disabled:
        raise PreventUpdate

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
    deleted_tile = no_update
    # if DELETE button pressed: pop deleted input_tile index and shift following indices left and adjust main layout
    if 'tile-close' in changed_id and num_tiles != 0:
        num_tiles -= 1
        flag = False
        for i in range(len(input_tiles)):
            if '{"index":{},"type":"tile-close"}.n_clicks'.replace("{}", str(i)) in changed_id:
                input_tiles.pop(i)
                flag = True
                deleted_tile = str(i)
            elif flag:
                input_tiles[i - 1] = change_index(input_tiles[i - 1], i - 1)
        children = get_tile_layout(num_tiles, input_tiles)
    # if NEW button pressed: adjust main layout and disable NEW button until it is unlocked at the end of callback chain
    elif 'button-new' in changed_id:
        if num_tiles == 4:
            raise PreventUpdate
        num_tiles += 1
        children = get_tile_layout(num_tiles, input_tiles)
    # else, a tab change was made, prevent update
    else:
        raise PreventUpdate
    # store the current number of tiles in NEW button's n_clicks data
    new_button = html.Button(
        className='master-nav', n_clicks=0, children=get_label('New'), id='button-new', disabled=True)
    return children, new_button, deleted_tile, num_tiles


# unlock NEW button after end of callback chain
@app.callback(
    Output('button-new', 'disabled'),
    [Input({'type': 'div-graph-options', 'index': ALL}, 'children')],
    [State('button-new', 'disabled')]
)
def _unlock_new_button(graph_options, disabled):
    """
    :param graph_options: Detects when the last callback, _update_graph_menu, in the UI update order finishes and
    encodes the state of all graph menus
    :return: Enables the NEW button
    """
    # do not unlock NEW button if already unlocked
    if not disabled:
        raise PreventUpdate
    return False


# *************************************************TAB LAYOUT********************************************************

# manage tab saves
@app.callback(
    [Output('tab-storage', 'data'),
     Output('tab-content-wrapper', 'data-active-tab'),
     Output('tab-header', 'children'),
     Output('tab-content', 'children'),
     Output('num-tiles-3', 'data-num-tiles')],
    [Input({'type': 'dashboard-tab', 'index': ALL}, 'n_clicks'),
     Input({'type': 'dashboard-tab-close', 'index': ALL}, 'n_clicks'),
     Input('tab-add', 'n_clicks')],
    [State('tab-content', 'children'),
     State('tab-content-wrapper', 'data-active-tab'),
     State('tab-storage', 'data'),
     State('tab-header', 'children'),
     State('button-new', 'disabled')]
)
def _change_tab(tab_clicks, tab_close_clicks, _tab_add_nclicks,
                tab_content, active_tab, data, tab_toggle_children, new_disabled):
    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
    # if page loaded (changed_id == '.') or new button is disabled, prevent update
    if changed_id == '.' or new_disabled:
        raise PreventUpdate
    # if user requested to add a new tab
    if 'tab-add.n_clicks' in changed_id:
        tab_toggle_children = tab_toggle_children + [
            html.Div([
                html.Button(
                    get_label("Tab"),
                    id={'type': 'dashboard-tab', 'index': len(tab_toggle_children)},
                    className='dashboard-tab-button'),
                html.Button(
                    "x",
                    id={'type': 'dashboard-tab-close', 'index': len(tab_toggle_children)},
                    className='dashboard-tab-close')],
                className='dashboard-tab')]
        data.append(get_default_tab_content())
        return data, active_tab, tab_toggle_children, no_update, no_update
    # if user requested to delete a tab
    if '"type":"dashboard-tab-close"}.n_clicks' in changed_id:
        deleted_tab_index = int(search(r'\d+', changed_id).group())
        # this is shifting logic to act like chrome or any other internet browser
        if deleted_tab_index == active_tab:
            if active_tab == len(data) - 1:
                new_tab = active_tab - 1
            else:
                new_tab = active_tab
            # if requesting to delete the only tab prevent it
            if new_tab < 0:
                raise PreventUpdate
        elif deleted_tab_index > active_tab:
            new_tab = active_tab
        else:
            new_tab = active_tab - 1
        # remove the tab and its x from the children
        del tab_toggle_children[deleted_tab_index]
        # remove the tabs data from the storage
        del data[deleted_tab_index]
        # shift all tab button indices down one following deleted tab
        for i in tab_toggle_children[deleted_tab_index:]:
            # decremement close button index
            i['props']['children'][0]['props']['id']['index'] -= 1
            # decrement tab button index
            i['props']['children'][1]['props']['id']['index'] -= 1
        # set active tab style as selected
        tab_toggle_children[new_tab]['props']['className'] = 'dashboard-tab-selected'
        # disable active tab button
        tab_toggle_children[new_tab]['props']['children'][0]['props']['disabled'] = True
        # set active tab close button style as selected
        tab_toggle_children[new_tab]['props']['children'][1]['props']['className'] = 'dashboard-tab-close-selected'
        # force a load if required else return new tab that's been shifted
        if deleted_tab_index == active_tab:
            return data, new_tab, tab_toggle_children, data[new_tab], no_update
        return data, new_tab, tab_toggle_children, no_update, no_update
    # else, user requested a tab change
    new_tab = int(search(r'\d+', changed_id).group())
    # if user requested the active tab, prevent update
    if new_tab == active_tab:
        raise PreventUpdate
    # else, user requested a different tab. Save the current tab content to the appropriate save location and swap tabs
    data[active_tab] = tab_content
    # set old active tab style as unselected
    tab_toggle_children[active_tab]['props']['className'] = 'dashboard-tab'
    # enable old active tab button
    tab_toggle_children[active_tab]['props']['children'][0]['props']['disabled'] = False
    # set old active tab close button style as unselected
    tab_toggle_children[active_tab]['props']['children'][1]['props']['className'] = 'dashboard-tab-close'
    # set new tab style as selected
    tab_toggle_children[new_tab]['props']['className'] = 'dashboard-tab-selected'
    # disable new tab button
    tab_toggle_children[new_tab]['props']['children'][0]['props']['disabled'] = True
    # set new tab close button style as selected
    tab_toggle_children[new_tab]['props']['children'][1]['props']['className'] = 'dashboard-tab-close-selected'
    # set the number of tiles to the number of tiles in the new tab
    num_tiles = data[new_tab][0]['props']['data-num-tiles']
    return data, new_tab, tab_toggle_children, data[new_tab], num_tiles


# update num-tiles
@app.callback(
    Output('num-tiles', 'data-num-tiles'),
    [Input('num-tiles-2', 'data-num-tiles'),
     Input('num-tiles-3', 'data-num-tiles')]
)
def update_num_tiles(input1, input2):
    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
    if 'num-tiles-2' in changed_id:
        result = input1
    else:
        result = input2
    return result


# *************************************************TILE LAYOUT********************************************************

# manage VIEW <-> CUSTOMIZE <--> LAYOUTS for each tab
for x in range(0, 4):
    @app.callback(
        [Output({'type': 'tile-view-content', 'index': x}, 'style'),
         Output({'type': 'tile-customize-content', 'index': x}, 'style'),
         Output({'type': 'tile-layouts-content', 'index': x}, 'style'),
         Output({'type': 'tile-view', 'index': x}, 'className'),
         Output({'type': 'tile-layouts', 'index': x}, 'className'),
         Output({'type': 'tile-customize', 'index': x}, 'className')],
        [Input({'type': 'tile-view', 'index': x}, 'n_clicks'),
         Input({'type': 'tile-customize', 'index': x}, 'n_clicks'),
         Input({'type': 'tile-layouts', 'index': x}, 'n_clicks')],
        [State({'type': 'tile-view-content', 'index': x}, 'style'),
         State({'type': 'tile-customize-content', 'index': x}, 'style'),
         State({'type': 'tile-layouts-content', 'index': x}, 'style'),
         State({'type': 'tile-view', 'index': x}, 'className'),
         State({'type': 'tile-customize', 'index': x}, 'className'),
         State({'type': 'tile-layouts', 'index': x}, 'className')]
    )
    def _switch_tile_tab(_view_clicks, _customize_clicks, _layouts_clicks, view_content_style_state,
                         customize_content_style_state, layouts_content_style_state,
                         view_state, customize_state, layouts_state):
        """
        :param _view_clicks: Detects the user clicking the VIEW button
        :param _customize_clicks: Detects the user clicking the CUSTOMIZE button
        :param view_content_style_state: Style of the VIEW tab, either VIEW_CONTENT_SHOW or
        VIEW_CONTENT_HIDE
        :param customize_content_style_state: Style of the CUSTOMIZE tab, either CUSTOMIZE_CONTENT_SHOW or
        CUSTOMIZE_CONTENT_HIDE
        :param view_state: ClassName of the VIEW button, either 'tile-nav-selected' or 'tile-nav'
        :param customize_state: ClassName of the CUSTOMIZE button, either 'tile-nav-selected' or 'tile-nav'
        :return: The styles of the CUSTOMIZE and VIEW tabs as being either hidden or shown, and the classNames of the
        VIEW and CUSTOMIZE buttons as being either selected or unselected
        """
        changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
        # if view button was pressed, display view content and set view button as selected
        if '"type":"tile-view"}.n_clicks' in changed_id:
            # protect against spam clicking
            if view_content_style_state == VIEW_CONTENT_SHOW:
                raise PreventUpdate
            view_content_style = VIEW_CONTENT_SHOW
            customize_content_style = CUSTOMIZE_CONTENT_HIDE
            layouts_content_style = LAYOUT_CONTENT_HIDE
            view_className = 'tile-nav-selected'
            customize_className = 'tile-nav'
            layouts_className = 'save-nav'
        # if customize button was pressed, display customize content and set customize button as selected
        elif '"type":"tile-customize"}.n_clicks' in changed_id:
            # protect against spam clicking
            if customize_content_style_state == CUSTOMIZE_CONTENT_SHOW:
                raise PreventUpdate
            view_content_style = VIEW_CONTENT_HIDE
            customize_content_style = CUSTOMIZE_CONTENT_SHOW
            layouts_content_style = LAYOUT_CONTENT_HIDE
            view_className = 'tile-nav'
            customize_className = 'tile-nav-selected'
            # if the main layout was updated by DELETE or NEW or page loaded (meaning changed_id == '.'), prevent update
            layouts_className = 'save-nav'
            # if layouts button was pressed, display layouts content and set layouts button as selected
        elif '"type":"tile-layouts"}.n_clicks' in changed_id:
            # protect against spam clicking
            if layouts_content_style_state == LAYOUT_CONTENT_SHOW:
                raise PreventUpdate
            view_content_style = VIEW_CONTENT_HIDE
            customize_content_style = CUSTOMIZE_CONTENT_HIDE
            layouts_content_style = LAYOUT_CONTENT_SHOW
            view_className = 'tile-nav'
            customize_className = 'tile-nav'
            layouts_className = 'save-nav-selected'
        # if the main layout was updated by DELETE or NEW or page loaded (meaning changed_id == '.') prevent update
        else:
            raise PreventUpdate
        return view_content_style, customize_content_style, layouts_content_style, view_className, layouts_className, \
               customize_className

# ************************************************CUSTOMIZE TAB*******************************************************
# update graph menu to match selected graph type
for x in range(4):
    @app.callback(
        Output({'type': 'div-graph-options', 'index': x}, 'children'),
        [Input({'type': 'data-set', 'index': x}, 'value'),
         Input({'type': 'data-set', 'index': 4}, 'value'),
         Input({'type': 'graph-type-dropdown', 'index': x}, 'value'),
         # ------------------------------------------------------------
         # added for loading
         # selected layout
         Input({'type': 'select-layout-dropdown', 'index': x}, 'value')
         # ------------------------------------------------------------
         ],
        [State({'type': 'tile-link', 'index': x}, 'className'),
         State({'type': 'div-graph-options', 'index': x}, 'children'),
         State({'type': 'tile', 'index': ALL}, 'className')]
    )
    def _update_graph_menu(df_name, master_df_name, selected_graph_type, selected_layout, link_state,
                           graph_options_state, input_tiles):
        """
        :param selected_graph_type: Selected graph type, ie. 'bar', 'line', etc.
        :param graph_options_state: State of the current graph options div
        :param input_tiles: List of the states of the classNames of all existing tiles
        :return: Graph menu corresponding to selected graph type
        """
        changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

        if '"type":"select-layout-dropdown"}.value' in changed_id and selected_layout is None:
            raise PreventUpdate

        if selected_layout is None:
            selected_layout = ''

        if link_state == 'fa fa-link':
            df_name = master_df_name
        # if graph type dropdown value changed or tile was created provide graph menu
        if '"type":"graph-type-dropdown"}.value' in changed_id or not graph_options_state \
                or '"type":"select-layout-dropdown"}.value' in changed_id or '"type":"data-set"}.value' in changed_id:
            # if graph type dropdown value changed the tile id is in changed_id
            if '"type":"graph-type-dropdown"}.value' in changed_id or '"type":"data-set"}.value' in changed_id:
                tile = search(r'\d+', changed_id).group()
                if tile == '4':
                    tile = dash.callback_context.inputs_list[0]['id']['index']
            # if tile was created the tile id is the index of the last tile
            else:
                tile = len(input_tiles) - 1
            # ------------------------------------------------------------
            # added for loading works for loading in
            # This causes the saved layout to load in the customization menu as long as the
            #  selected graph is same as saved
            if selected_layout != '' and (saved_layouts[selected_layout]['Graph Type'] == selected_graph_type
                                          or 'data-sets' in changed_id):
                selected_graph_type = saved_layouts[selected_layout]['Graph Type']
                x_axis = no_update
                y_axis = no_update
                measure_type = no_update
                number_of_columns = no_update
                axis_measure = no_update
                graphed_variables = no_update
                graph_orientation = no_update
                if selected_graph_type == 'Line' or selected_graph_type == 'Scatter' or selected_graph_type == 'Bar':
                    x_axis = str(saved_layouts[selected_layout]['Args List'][0])
                    measure_type = str(saved_layouts[selected_layout]['Args List'][1])
                    y_axis = saved_layouts[selected_layout]['Args List'][2]
                elif selected_graph_type == 'Box Plot':
                    axis_measure = str(saved_layouts[selected_layout]['Args List'][0])
                    graphed_variables = saved_layouts[selected_layout]['Args List'][1]
                    graph_orientation = str(saved_layouts[selected_layout]['Args List'][2])
                else:
                    number_of_columns = int(saved_layouts[selected_layout]['Args List'][1])
            else:
                x_axis = no_update
                y_axis = no_update
                measure_type = no_update
                number_of_columns = no_update
                axis_measure = no_update
                graphed_variables = no_update
                graph_orientation = no_update
                if selected_graph_type == 'Line' or selected_graph_type == 'Scatter':
                    x_axis = str(X_AXIS_OPTIONS[0])
                    y_axis = str(LOADED_DFS[df_name].DATA_OPTIONS[0])
                    measure_type = str(LOADED_DFS[df_name].MEASURE_TYPE_OPTIONS[0])
                elif selected_graph_type == 'Box Plot':
                    axis_measure = str(LOADED_DFS[df_name].MEASURE_TYPE_OPTIONS[0])
                    graphed_variables = str(LOADED_DFS[df_name].DATA_OPTIONS[0])
                    graph_orientation = 'Horizontal'
                elif selected_graph_type == 'Table':
                    number_of_columns = 15
                else:
                    bar_x_axis_options = ['Specific Item', 'Variable Names']
                    x_axis = str(bar_x_axis_options[0])
                    y_axis = str(LOADED_DFS[df_name].DATA_OPTIONS[0])
                    measure_type = str(LOADED_DFS[df_name].MEASURE_TYPE_OPTIONS[0])
            # ------------------------------------------------------------
            # apply graph selection and generate menu
            if selected_graph_type == 'Line':
                menu = get_line_graph_menu(tile, x_axis, y_axis, measure_type, df_name)
            elif selected_graph_type == 'Bar':
                menu = get_bar_graph_menu(tile, x_axis, y_axis, measure_type, df_name)
            elif selected_graph_type == 'Scatter':
                menu = get_scatter_graph_menu(tile, x_axis, y_axis, measure_type, df_name)
            elif selected_graph_type == 'Table':
                menu = get_table_graph_menu(tile, number_of_columns)
            elif selected_graph_type == 'Box Plot':
                menu = get_box_plot_menu(tile, axis_measure, graphed_variables, graph_orientation, df_name)  #
            else:
                raise PreventUpdate
        # else, make no changes
        else:
            raise PreventUpdate
        return menu

# ************************************************LAYOUTS TAB*******************************************************

for y in range(0, 4):
    @app.callback(
        [  # save message
            Output({'type': 'save-message', 'index': y}, 'children'),
            # saved-graphs, saved layouts options
            Output({'type': 'select-layout-dropdown', 'index': y}, 'options'),
            # remove, delete layout options
            Output({'type': 'delete-layout-dropdown', 'index': y}, 'options'),
            # layout-div, dropdown that holds all of the saved layouts options
            Output({'type': 'select-layout-dropdown-div', 'index': y}, 'children'),
            # delete-layout, drop down that holds all of the saved layouts for deleting
            Output({'type': 'delete-layout-dropdown-div', 'index': y}, 'children'),
        ],
        [  # save, the save button
            Input({'type': 'save-button', 'index': ALL}, 'n_clicks'),
            # confirm delete button
            Input({'type': 'confirm-delete-button', 'index': ALL}, 'n_clicks')
        ],
        [
            State({'type': 'select-layout-dropdown', 'index': y}, 'options'),
            # remove, graph to remove
            State({'type': 'delete-layout-dropdown', 'index': ALL}, 'value'),
            # the inputs that make the unique layout, these will be different due to the different data and set up
            # tile title
            State({'type': 'tile-title', 'index': ALL}, 'value'),
            # Link state
            State({'type': 'tile-link', 'index': y}, 'className'),
            # ---------------------------------------------------
            # Data set info
            State({'type': 'data-set', 'index': y}, 'value'),
            State({'type': 'data-set', 'index': 4}, 'value'),
            # From customize tab
            # graph type
            State({'type': 'graph-type-dropdown', 'index': y}, 'value'),
            # x-axis args_list[0], y-axis args_list[1], measure type args_list[3]
            State({'type': 'args-value: {}'.replace("{}", str(y)), 'index': ALL}, 'value'),
            # ---------------------------------------------------
            # from data menu master
            # year start
            State({'type': 'start-year-input', 'index': 4}, 'value'),
            # year end
            State({'type': 'end-year-input', 'index': 4}, 'value'),
            # hierarchy toggle
            State({'type': 'hierarchy-toggle', 'index': 4}, 'value'),
            # level filter
            State({'type': 'hierarchy_level_dropdown', 'index': 4}, 'value'),
            # specific dropdown
            State({'type': 'hierarchy_specific_dropdown', 'index': 4}, 'value'),
            # hierarchy display list
            State({'type': 'hierarchy_display_button', 'index': 4}, 'children'),
            State({'type': 'graph_children_toggle', 'index': 4}, 'value'),
            State({'type': 'hierarchy_specific_dropdown', 'index': 4}, 'options'),
            # fiscal year toggle
            State({'type': 'fiscal-year-toggle', 'index': 4}, 'value'),
            # radio time frame
            State({'type': 'radio-timeframe', 'index': 4}, 'value'),
            # secondary input start (week, quarter, month)
            State({'type': 'start-secondary-input', 'index': 4}, 'value'),
            # secondary input end (week, quarter, month)
            State({'type': 'end-secondary-input', 'index': 4}, 'value'),
            # last x time period
            State({'type': 'num-periods', 'index': 4}, 'value'),
            # time period
            State({'type': 'period-type', 'index': 4}, 'value'),
            # tab
            State({'type': 'start-year-input', 'index': 4}, 'name'),
            # ---------------------------------------------------
            # from data menu for followers
            # year start
            State({'type': 'start-year-input', 'index': y}, 'value'),
            # year end
            State({'type': 'end-year-input', 'index': y}, 'value'),
            # hierarchy toggle
            State({'type': 'hierarchy-toggle', 'index': y}, 'value'),
            # level filter value
            State({'type': 'hierarchy_level_dropdown', 'index': y}, 'value'),
            # specific dropdown value
            State({'type': 'hierarchy_specific_dropdown', 'index': y}, 'value'),
            # hierarchy display list
            State({'type': 'hierarchy_display_button', 'index': y}, 'children'),
            State({'type': 'graph_children_toggle', 'index': y}, 'value'),
            State({'type': 'hierarchy_specific_dropdown', 'index': y}, 'options'),
            # fiscal year toggle
            State({'type': 'fiscal-year-toggle', 'index': y}, 'value'),
            # radio time frame
            State({'type': 'radio-timeframe', 'index': y}, 'value'),
            # secondary input start (week, quarter, month)
            State({'type': 'start-secondary-input', 'index': y}, 'value'),
            # secondary input end (week, quarter, month)
            State({'type': 'end-secondary-input', 'index': y}, 'value'),
            # last x time period
            State({'type': 'num-periods', 'index': y}, 'value'),
            # time period
            State({'type': 'period-type', 'index': y}, 'value'),
            # tab
            State({'type': 'start-year-input', 'index': y}, 'name')
        ]
    )
    def save_graph(save_clicks, delete_clicks, select_layout_options, remove_layout, graph_title, link_state, df_name,
                   master_df_name, graph_type, args_list,
                   master_year_start, master_year_end, master_hierarchy_toggle, master_hierarchy_level_dropdown,
                   master_hierarchy_specific_dropdown, master_state_of_display, master_graph_children_toggle,
                   master_hierarchy_specific_dropdown_options, master_fiscal_toggle,
                   master_input_method, master_secondary_start, master_secondary_end, master_x_time_period,
                   master_period_type, master_tab, year_start, year_end, hierarchy_toggle, hierarchy_level_dropdown,
                   hierarchy_specific_dropdown, state_of_display, graph_children_toggle,
                   hierarchy_specific_dropdown_options, fiscal_toggle, input_method, secondary_start,
                   secondary_end, x_time_period, period_type, tab):
        if link_state == 'fa fa-link':
            fiscal_toggle = master_fiscal_toggle
            year_start = master_year_start
            year_end = master_year_end
            secondary_start = master_secondary_start
            secondary_end = master_secondary_end
            x_time_period = master_x_time_period
            period_type = master_period_type
            input_method = master_input_method
            hierarchy_specific_dropdown = master_hierarchy_specific_dropdown
            hierarchy_toggle = master_hierarchy_toggle
            hierarchy_level_dropdown = master_hierarchy_level_dropdown
            state_of_display = master_state_of_display
            tab = master_tab
            df_name = master_df_name
            graph_children_toggle = master_graph_children_toggle
            hierarchy_specific_dropdown_options = master_hierarchy_specific_dropdown_options

        if type(state_of_display) == dict:
            state_of_display = [state_of_display]
        changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
        changed_index = 0
        if changed_id != '.':
            changed_index = int(search(r'\d+', changed_id).group())
        tile_index = int(dash.callback_context.states_list[3]['id']['index'])
        # if this tile was the one that was triggered, proceed
        if tile_index < changed_index and '"type":"save-button"}.n_clicks' in changed_id:
            graph_title = graph_title[changed_index]
            save_layout_state(graph_title, None)
            save_message = no_update
            available_to_load = [{
                'label': key, 'value': key} for key in saved_layouts]
            available_to_delete = [{
                'label': key, 'value': key} for key in saved_layouts]
            loadable_layouts_dropdown = no_update
            deletable_layouts_dropdown = no_update
        elif '"type":"save-button"}.n_clicks' in changed_id or '"type":"confirm-delete-button"' in changed_id:
            graph_title = graph_title[changed_index]
            remove_layout = remove_layout[changed_index]
            # this is probably the reason why we are getting the two output objects when we use all as the inputs
            # Checks to see if a title has been inputted and if the user has pressed the save button
            if '"type":"save-button"}.n_clicks' in changed_id:
                if graph_title == '':
                    graph_title = 'Untitled Graph {}'.format(len(select_layout_options))
                # checks to see if the title input is already in use
                if graph_title in saved_layouts and saved_layouts[graph_title] is not None:
                    save_message = get_label('A graph already has this title please enter a different title')
                    # Outputs a new input element with no value
                else:
                    # elements to save are all of the attributes that effect what the graph is displaying
                    # this is for level filter
                    if hierarchy_toggle == 'Level Filter':
                        elements_to_save = {'Graph Type': graph_type,
                                            'Args List': args_list,
                                            'Fiscal Toggle': fiscal_toggle,
                                            'Start Year': year_start,
                                            'End Year': year_end,
                                            'Secondary Start': secondary_start,
                                            'Secondary End': secondary_end,
                                            'Input Method': input_method,
                                            'Time period': x_time_period,
                                            'Period Type': period_type,
                                            'Selected Tab': tab,
                                            'Hierarchy Toggle': hierarchy_toggle,
                                            'Hierarchy Level Value': hierarchy_level_dropdown,
                                            'Tile Index': tile_index,
                                            'Data Set': df_name}
                    else:
                        elements_to_save = {'Graph Type': graph_type,
                                            'Args List': args_list,
                                            'Fiscal Toggle': fiscal_toggle,
                                            'Start Year': year_start,
                                            'End Year': year_end,
                                            'Secondary Start': secondary_start,
                                            'Secondary End': secondary_end,
                                            'Input Method': input_method,
                                            'Time period': x_time_period,
                                            'Period Type': period_type,
                                            'Selected Tab': tab,
                                            'Hierarchy Toggle': hierarchy_toggle,
                                            'Hiearchy Specific Value': hierarchy_specific_dropdown,
                                            'Hierarchy Graph All Toggle': graph_children_toggle,
                                            'Hierarchy Dropdown Options': hierarchy_specific_dropdown_options,
                                            'Tile Index': tile_index,
                                            'State Of Display': state_of_display,
                                            'Data Set': df_name}
                    # calls the save_graph_state function to save the graph to the sessions dictionary
                    save_layout_state(graph_title, elements_to_save)
                    # saves the graph title and layout to the file where you are storing all of the saved layouts
                    save_layout_to_file(saved_layouts)
                    # saves the graph layout to the database
                    save_layout_to_db(graph_title)
                    save_message = get_label('You have saved the state.')
                    # Outputs a new input element with no value
                # checks to see if a layout has been selected to delete in the remove layout drop down
            else:
                save_message = ''
            if remove_layout != '' and '"type":"confirm-delete-button"' in changed_id:
                # calls the delete_layout function that removes the selected layout from the saved layouts file
                delete_layout(remove_layout, saved_layouts)
                # outputs a new drop down for selecting
                deletable_layouts_dropdown = [
                    dcc.Dropdown(id={'type': 'delete-layout-dropdown', 'index': tile_index},
                                 # may need to return options in a callback
                                 options=[{
                                     'label': key, 'value': key} for key in saved_layouts
                                 ],
                                 style={'width': '400px', 'font-size': '13px'},
                                 value='')]
            else:
                deletable_layouts_dropdown = no_update
            # Outputs new options for the drop down
            available_to_delete = [{
                'label': key, 'value': key} for key in saved_layouts]
            # Outputs a new dropdown menu for selecting the saved layouts
            loadable_layouts_dropdown = [
                dcc.Dropdown(id={'type': 'select-layout-dropdown', 'index': tile_index},
                             # may need to return options in a callback
                             options=[{
                                 'label': key, 'value': key} for key in saved_layouts
                             ],
                             style={'width': '400px', 'font-size': '13px'},
                             value=''
                             )]
            # Outputs new options for selecting the delete layout drop down
            available_to_load = [{
                'label': key, 'value': key} for key in saved_layouts]
        else:
            save_message = no_update
            available_to_load = [{
                'label': key, 'value': key} for key in saved_layouts]
            available_to_delete = [{
                'label': key, 'value': key} for key in saved_layouts]
            loadable_layouts_dropdown = no_update
            deletable_layouts_dropdown = no_update

        return save_message, available_to_load, available_to_delete, loadable_layouts_dropdown, \
               deletable_layouts_dropdown


# dashboard saving
@app.callback(
    [  # save message for the dashboard
        Output('save-message-dashboard', 'children'),
        # remove, delete layout options
        Output('delete-dashboard', 'options'),
        # layout-div, dropdown that holds all of the saved layouts options
        Output('delete-dashboard-div', 'children'),
        # input-div, holds the input function for entering the layout title
        Output('dashboard-title', 'value'),
    ],
    [  # save, the save button for the dashboard
        Input('button-save-dashboard', 'n_clicks'),
        # dashboard to delete
        Input('delete-dashboard', 'value'),
    ],
    [State('delete-dashboard', 'options'),
     # dashboard title
     State('dashboard-title', 'value'),
     # the inputs that make the unique layout, these will be different due to the different data and set up
     # tile title
     State({'type': 'tile-title', 'index': ALL}, 'value'),
     # index of tile
     State({'type': 'tile-index', 'index': ALL}, 'data-tile-index'),
     # Link state
     State({'type': 'tile-link', 'index': ALL}, 'className'),
     # ---------------------------------------------------
     # From customize tab
     # graph type
     State({'type': 'graph-type-dropdown', 'index': ALL}, 'value'),
     # x-axis args_list[0], y-axis args_list[1], measure type args_list[3]
     State({'type': 'args-value: {}'.replace("{}", str(0)), 'index': ALL}, 'value'),
     State({'type': 'args-value: {}'.replace("{}", str(1)), 'index': ALL}, 'value'),
     State({'type': 'args-value: {}'.replace("{}", str(2)), 'index': ALL}, 'value'),
     State({'type': 'args-value: {}'.replace("{}", str(3)), 'index': ALL}, 'value'),
     # ---------------------------------------------------
     # year start
     State({'type': 'start-year-input', 'index': ALL}, 'value'),
     # year end
     State({'type': 'end-year-input', 'index': ALL}, 'value'),
     # hierarchy toggle
     State({'type': 'hierarchy-toggle', 'index': ALL}, 'value'),
     # level filter
     State({'type': 'hierarchy_level_dropdown', 'index': ALL}, 'value'),
     # specific dropdown
     State({'type': 'hierarchy_specific_dropdown', 'index': ALL}, 'value'),
     # hierarchy display list
     State({'type': 'hierarchy_display_button', 'index': ALL}, 'children'),
     State({'type': 'graph_children_toggle', 'index': ALL}, 'value'),
     State({'type': 'hierarchy_specific_dropdown', 'index': ALL}, 'options'),
     # fiscal year toggle
     State({'type': 'fiscal-year-toggle', 'index': ALL}, 'value'),
     # radio time frame
     State({'type': 'radio-timeframe', 'index': ALL}, 'value'),
     # secondary input start (week, quarter, month)
     State({'type': 'start-secondary-input', 'index': ALL}, 'value'),
     # secondary input end (week, quarter, month)
     State({'type': 'end-secondary-input', 'index': ALL}, 'value'),
     # last x time period
     State({'type': 'num-periods', 'index': ALL}, 'value'),
     # time period
     State({'type': 'period-type', 'index': ALL}, 'value'),
     # tab
     State({'type': 'start-year-input', 'index': ALL}, 'name'),
     ]
)
def save_dashboard(save_clicks, remove_dashboard, delete_layout_options, dashboard_title, graph_title, tile_index,
                   link_state, graph_type,
                   args_list_0, args_list_1, args_list_2, args_list_3, year_start, year_end, hierarchy_toggle,
                   hierarchy_level_dropdown, hierarchy_specific_dropdown, state_of_display, graph_children_toggle,
                   hierarchy_specific_dropdown_options, fiscal_toggle, input_method,
                   secondary_start, secondary_end, x_time_period, period_type, tab):
    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
    elements_to_save = []

    if changed_id == '.':
        raise PreventUpdate

    if type(state_of_display) == dict:
        state_of_display = [state_of_display]

    save_message = no_update
    deletable_dashboards_dropdown = no_update
    dashboard_title_output = no_update

    able_to_save = True
    if 'button-save-dashboard' in changed_id:
        if dashboard_title == '':
            dashboard_title = 'Untitled Dashboard {}'.format(len(delete_layout_options))
        for num in range(0, len(tile_index)):
            graph_title_save = graph_title[num]
            tile_index_save = tile_index[num]
            link_state_save = link_state[num]
            graph_type_save = graph_type[num]
            args_list_0_save = args_list_0
            args_list_1_save = args_list_1
            args_list_2_save = args_list_2
            args_list_3_save = args_list_3
            year_start_save = year_start[num]
            year_end_save = year_end[num]
            hierarchy_toggle_save = hierarchy_toggle[num]
            hierarchy_level_dropdown_save = hierarchy_level_dropdown[num]
            hierarchy_specific_dropdown_save = hierarchy_specific_dropdown[num]
            state_of_display_save = state_of_display[num]
            fiscal_toggle_save = fiscal_toggle[num]
            input_method_save = input_method[num]
            secondary_start_save = secondary_start[num]
            secondary_end_save = secondary_end[num]
            x_time_period_save = x_time_period[num]
            period_type_save = period_type[num]
            tab_save = tab[num]
            graph_children_toggle = graph_children_toggle[num]
            hierarchy_specific_dropdown_options = hierarchy_specific_dropdown_options[num]
            if num == 0:
                args_list = args_list_0_save
            elif num == 1:
                args_list = args_list_1_save
            elif num == 2:
                args_list = args_list_2_save
            else:
                args_list = args_list_3_save
            if hierarchy_toggle == 'Level Filter':
                elements_to_save.append({'Graph Type': graph_type_save,
                                         'Args List': args_list,
                                         'Fiscal Toggle': fiscal_toggle_save,
                                         'Start Year': year_start_save,
                                         'End Year': year_end_save,
                                         'Secondary Start': secondary_start_save,
                                         'Secondary End': secondary_end_save,
                                         'Input Method': input_method_save,
                                         'Time period': x_time_period_save,
                                         'Period Type': period_type_save,
                                         'Selected Tab': tab_save,
                                         'Hierarchy Toggle': hierarchy_toggle_save,
                                         'Hierarchy Level Value': hierarchy_level_dropdown_save,
                                         'Tile Index': tile_index_save,
                                         'Graph Title:': graph_title_save,
                                         'Link State': link_state_save})
            else:
                elements_to_save.append({'Graph Type': graph_type_save,
                                         'Args List': args_list,
                                         'Fiscal Toggle': fiscal_toggle_save,
                                         'Start Year': year_start_save,
                                         'End Year': year_end_save,
                                         'Secondary Start': secondary_start_save,
                                         'Secondary End': secondary_end_save,
                                         'Input Method': input_method_save,
                                         'Time period': x_time_period_save,
                                         'Period Type': period_type_save,
                                         'Selected Tab': tab_save,
                                         'Hierarchy Toggle': hierarchy_toggle_save,
                                         'Hiearchy Specific Value': hierarchy_specific_dropdown_save,
                                         'Hierarchy Graph All Toggle': graph_children_toggle,
                                         'Hierarchy Dropdown Options': hierarchy_specific_dropdown_options,
                                         'Tile Index': tile_index_save,
                                         'State Of Display': state_of_display_save,
                                         'Graph Title:': graph_title_save,
                                         'Link State': link_state_save})
            if len(elements_to_save) >= 1 and able_to_save:
                elements_to_save = get_dashboard_attributes(elements_to_save)
                # calls the save_graph_state function to save the graph to the sessions dictionary
                save_dashboard_state(dashboard_title, elements_to_save)
                # saves the graph title and layout to the file where you are storing all of the saved layouts
                save_dashboard_to_file(saved_dashboards)
                save_message = get_label('You have saved the state.')
                # Outputs a new input element with no value
                dashboard_title_output = dashboard_title
    elif 'delete-dashboard' in changed_id:
        if remove_dashboard != '':
            # calls the delete_layout function that removes the selected layout from the saved layouts file
            delete_dashboard(remove_dashboard, saved_dashboards)
        save_message = ''
        deletable_dashboards_dropdown = [
            dcc.Dropdown(id='delete-dashboard',
                         options=[{
                             'label': key, 'value': key} for key in saved_dashboards
                         ],
                         style={'width': '300px', 'font-size': '13px'},
                         placeholder=get_label('Delete a dashboard layout...'),
                         value='')
        ]
        if remove_dashboard == dashboard_title:
            dashboard_title_output = ''
    delete_options = [{
        'label': key, 'value': key} for key in saved_dashboards
    ]

    return save_message, delete_options, deletable_dashboards_dropdown, dashboard_title_output


# ************************************************DATA SIDE-MENU******************************************************

# edits made for loading
# change link button appearance
@app.callback(
    Output({'type': 'tile-link', 'index': MATCH}, 'className'),
    [
        # selected layout
        Input({'type': 'select-layout-dropdown', 'index': ALL}, 'value'),
        Input({'type': 'tile-link', 'index': MATCH}, 'n_clicks')
    ],
    [State({'type': 'tile-link', 'index': MATCH}, 'className'),
     ]
)
def _change_link(selected_layout, _link_clicks, link_state):
    """
    :param _link_clicks: Detects the user clicking the link/unlink icon
    :param link_state: State of the link/unlink icon
    :return: New state of the link/unlink icon
    """
    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    # if link button was not pressed, do not update
    if '.' == changed_id or selected_layout is None:
        raise PreventUpdate
    else:
        changed_index = int(search(r'\d+', changed_id).group())

    if '"type":"select-layout-dropdown"}.value' in changed_id:
        selected = selected_layout[changed_index]
        if selected_layout != '' and selected in saved_layouts:
            if link_state == 'fa fa-link':
                link_state = 'fa fa-unlink'
            else:
                raise PreventUpdate
    if f'"index":{changed_index},"type":"tile-link"}}.n_clicks' in changed_id:
        # if link button was pressed, toggle the link icon linked <--> unlinked
        link_state = 'fa fa-unlink' if link_state == 'fa fa-link' else 'fa fa-link'

    return link_state


# edits made for loading
# clear/copy tile data
@app.callback(
    [Output({'type': 'data-tile', 'index': 0}, 'children'),
     Output({'type': 'data-tile', 'index': 1}, 'children'),
     Output({'type': 'data-tile', 'index': 2}, 'children'),
     Output({'type': 'data-tile', 'index': 3}, 'children')],
    [Input('tile-closed-trigger', 'data-'),
     Input({'type': 'tile-link', 'index': ALL}, 'className'),
     # selected layout
     Input({'type': 'select-layout-dropdown', 'index': ALL}, 'value'),
     Input({'type': 'data-set', 'index': 3}, 'value')],
    [State({'type': 'data-tile', 'index': ALL}, 'children')]
)
def _clear_and_copy_data_menu(closed_tile, links_style, selected_layout, df_name, data_states):
    """
    :param closed_tile: Detects when a tile has been deleted and encodes the index of the deleted tile
    param links_style: State of all link/unlink icons and detects user clicking a link icon
    :param data_states: State of all data side-menus
    :return: Data side-menus for all 5 side-menus
    """

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
    data = [no_update, no_update, no_update, no_update]
    # if NEW button was clicked, prevent update
    if '.' == changed_id or selected_layout is None:
        raise PreventUpdate
    # link button for a tile was toggled
    elif '"type":"tile-link"}.className' in changed_id:
        changed_index = int(search(r'\d+', changed_id).group())
        selected = selected_layout[changed_index]
        # unlinked --> linked: prevent update for all data menus except fourth to trigger display/hide data menu
        if links_style[changed_index] == 'fa fa-link':
            data[3] = data_states[3]
        # if linked --> unlinked: copy master tile data to unique tile data
        elif links_style[changed_index] == 'fa fa-unlink' and selected == '':
            master_copy = copy.deepcopy(data_states[4])
            data[changed_index] = change_index(master_copy, changed_index)
    # if a tile was deleted clear tile 4 data and shift data for tiles following the deleted tile and < index 4 left
    elif changed_id == 'tile-closed-trigger.data-':
        data_copy = copy.deepcopy(data_states)
        flag = False
        for i in range(4):
            if i == int(closed_tile):
                flag = True
            if flag and not i == 3:
                data[i] = change_index(data_copy[i + 1], i)
            elif flag and i == 3:
                data[3] = get_data_menu(3, df_name)
    return data[0], data[1], data[2], data[3],


# display or hide side menu for selected tile
@app.callback(
    [Output({'type': 'data-tile', 'index': 0}, 'style'),
     Output({'type': 'data-tile', 'index': 1}, 'style'),
     Output({'type': 'data-tile', 'index': 2}, 'style'),
     Output({'type': 'data-tile', 'index': 3}, 'style'),
     Output({'type': 'data-tile', 'index': 4}, 'style')],
    [Input({'type': 'tile', 'index': ALL}, 'dir'),
     Input({'type': 'tile-data', 'index': ALL}, 'n_clicks'),
     Input({'type': 'data-menu-close', 'index': ALL}, 'n_clicks'),
     Input({'type': 'select-layout-dropdown', 'index': ALL}, 'value')],
    [State({'type': 'tile-link', 'index': ALL}, 'className'),
     State({'type': 'data-tile', 'index': ALL}, 'style')]
)
def _show_data_menu(_tile, _data_clicks, _close_clicks, _load_clicks, link_state, sidemenu_style_states):
    """
    :param _tile: Detects NEW/DELETE changes to div body
    :param _data_clicks: Detects user clicking DATA button within tile
    :param _close_clicks: Detects user clicking close ('x') button in the top right of a tile
    :param _load_clicks: Detects user loading a saved tile
    :param link_state: State of all link/unlink icons
    :param sidemenu_style_states: State of all data side-menu styles, either DATA_CONTENT_SHOW or DATA_CONTENT_HIDE
    :return: Styles to display or hide appropriate data side-menu
    """
    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
    # if no data submenu is active AND data display not requested - no update
    if sidemenu_style_states.count(DATA_CONTENT_SHOW) == 0 and '"type":"tile-data"}.n_clicks' not in changed_id \
            or _load_clicks is None:
        raise PreventUpdate
    # by default all data sidebars remain hidden, previously displayed side-menu is the only DATA_CONTENT_HIDE entry
    sidemenu_styles = [None, None, None, None, None]
    for i in range(5):
        if '"type":"select-layout-dropdown"' in changed_id:
            sidemenu_styles[i] = DATA_CONTENT_HIDE
        elif sidemenu_style_states == DATA_CONTENT_HIDE:
            sidemenu_styles[i] = no_update
        else:
            sidemenu_styles[i] = DATA_CONTENT_HIDE
    # if a tile's data button is clicked, display that tiles' data menu
    if '"type":"tile-data"}.n_clicks' in changed_id:
        changed_index = int(search(r'\d+', changed_id).group())
        # if tile is slaved to master display master data side-menu
        if link_state[changed_index] == 'fa fa-link':
            # check for spam clicking
            if sidemenu_style_states[4] == DATA_CONTENT_SHOW:
                raise PreventUpdate
            sidemenu_styles[4] = DATA_CONTENT_SHOW
        # if tile is not linked to master display unique data side-menu
        else:
            # check for spam clicking
            if sidemenu_style_states[changed_index] == DATA_CONTENT_SHOW:
                raise PreventUpdate
            sidemenu_styles[changed_index] = DATA_CONTENT_SHOW
    return sidemenu_styles[0], sidemenu_styles[1], sidemenu_styles[2], sidemenu_styles[3], sidemenu_styles[4]


# highlight tiles slaved to displayed data sidebar
for x in range(4):
    @app.callback(
        Output({'type': 'tile', 'index': x}, 'className'),
        [Input({'type': 'data-tile', 'index': ALL}, 'style')],
        [State({'type': 'data-tile', 'index': x}, 'style'),
         State({'type': 'data-tile', 'index': 4}, 'style'),
         State({'type': 'tile-link', 'index': x}, 'className')]
    )
    def _highlight_slaved_tiles(_sidebar_styles, sidebar_style, master_sidebar_style, link_state):
        """
        :param _sidebar_styles: Detects hiding/showing of data side-menus
        :param sidebar_style: State of the style of the data side-menu
        :param master_sidebar_style: State of the style of the master data side-menu
        :param link_state: State of the link/unlink icon
        :return: Highlights tiles slaved to the displayed date side-menu
        """
        changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
        if changed_id == '.':
            raise PreventUpdate
        if ('"type":"data-tile"}.style' in changed_id) and (sidebar_style == DATA_CONTENT_SHOW
                                                            or (master_sidebar_style == DATA_CONTENT_SHOW
                                                                and link_state == 'fa fa-link')):
            tile_class = 'tile-highlight'
        else:
            tile_class = 'tile-container'
        return tile_class

# ************************************************ LOADING ******************************************************


for y in range(0, 4):
    @app.callback(
        [  # data set
            Output({'type': 'data-set', 'index': y}, 'value'),
            # From customize tab
            # graph type
            Output({'type': 'graph-type-dropdown', 'index': y}, 'value'),
            # ---------------------------------------------------
            # from data menu for followers
            Output({'type': 'radio-timeframe', 'index': y}, 'value'),
            Output({'type': 'num-periods', 'index': y}, 'value'),
            Output({'type': 'period-type', 'index': y}, 'value'),
            # year type
            Output({'type': 'fiscal-year-toggle', 'index': y}, 'value'),
            # tab (division type)
            Output({'type': 'start-year-input', 'index': y}, 'name'),
            # Hierarchy toggle
            Output({'type': 'hierarchy-toggle', 'index': y}, 'value'),
            # level filter value
            Output({'type': 'hierarchy_level_dropdown', 'index': y}, 'value'),
            Output({'type': 'hierarchy_display_button_wrapper', 'index': y}, 'children'),
            Output({'type': 'graph_children_toggle', 'index': y}, 'value'),
            Output({'type': 'hierarchy_specific_dropdown', 'index': y}, 'options'),
            # start of year
            Output({'type': 'start-year-input', 'index': y}, 'value'),
            # end of year
            Output({'type': 'end-year-input', 'index': y}, 'value'),
            # secondary start
            Output({'type': 'start-secondary-input', 'index': y}, 'value'),
            # secondary end
            Output({'type': 'end-secondary-input', 'index': y}, 'value'),
            # graph title
            Output({'type': 'tile-title', 'index': y}, 'value')
        ],
        [  # selected layout
            Input({'type': 'select-layout-dropdown', 'index': y}, 'value')])
    def load_layout(selected_layout):
        changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
        if changed_id == '.' or selected_layout is None:
            raise PreventUpdate
        if '"type":"select-layout-dropdown"}.value' in changed_id and selected_layout != '' and selected_layout in \
                saved_layouts:
            if 'Untitled Graph ' in selected_layout:
                title = ''
            else:
                title = selected_layout
            if saved_layouts[selected_layout]['Hierarchy Toggle'] == 'Level Filter':
                return saved_layouts[selected_layout]['Data Set'], saved_layouts[selected_layout]['Graph Type'], \
                       saved_layouts[selected_layout]['Input Method'], saved_layouts[selected_layout]['Time period'], \
                       saved_layouts[selected_layout]['Period Type'], \
                       saved_layouts[selected_layout]['Fiscal Toggle'], saved_layouts[selected_layout]['Selected Tab'], \
                       saved_layouts[selected_layout]['Hierarchy Toggle'], \
                       saved_layouts[selected_layout]['Hierarchy Level Value'], no_update, no_update, no_update, \
                       saved_layouts[selected_layout]['Start Year'], saved_layouts[selected_layout]['End Year'], \
                       saved_layouts[selected_layout]['Secondary Start'], \
                       saved_layouts[selected_layout]['Secondary End'], title
            else:
                tile_index = int(dash.callback_context.inputs_list[0]['id']['index'])
                hierarchy_display = html.Div(
                    children=saved_layouts[selected_layout]['State Of Display'],
                    id={'type': 'hierarchy_display_button', 'index': tile_index},
                    style={'display': 'inline-block', 'overflow-x': 'scroll', 'width': '100%', 'whiteSpace': 'nowrap',
                           'height': '60px'})
                return saved_layouts[selected_layout]['Data Set'], saved_layouts[selected_layout]['Graph Type'], \
                       saved_layouts[selected_layout]['Input Method'], saved_layouts[selected_layout]['Time period'], \
                       saved_layouts[selected_layout]['Period Type'], \
                       saved_layouts[selected_layout]['Fiscal Toggle'], \
                       saved_layouts[selected_layout]['Selected Tab'], \
                       saved_layouts[selected_layout]['Hierarchy Toggle'], no_update, hierarchy_display, \
                       saved_layouts[selected_layout]['Hierarchy Graph All Toggle'], \
                       saved_layouts[selected_layout]['Hierarchy Dropdown Options'], \
                       saved_layouts[selected_layout]['Start Year'], saved_layouts[selected_layout]['End Year'], \
                       saved_layouts[selected_layout]['Secondary Start'], \
                       saved_layouts[selected_layout]['Secondary End'], title
        else:
            raise PreventUpdate
