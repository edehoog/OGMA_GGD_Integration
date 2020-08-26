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
from dash.dependencies import Input, Output, State, ALL, MATCH, ClientsideFunction
from dash.exceptions import PreventUpdate
from re import search
from dash import no_update
from urllib.parse import parse_qsl

# Internal Packages
from apps.OPG001.layouts import get_line_graph_menu, get_bar_graph_menu, get_scatter_graph_menu, get_table_graph_menu, \
    get_tile_layout, change_index, get_box_plot_menu, get_default_tab_content, get_layout_dashboard, get_layout_graph,\
    get_data_menu, get_customize_content, get_div_body
from apps.OPG001.app import app
from apps.OPG001.data import VIEW_CONTENT_HIDE, VIEW_CONTENT_SHOW, CUSTOMIZE_CONTENT_HIDE, CUSTOMIZE_CONTENT_SHOW, \
    DATA_CONTENT_HIDE, DATA_CONTENT_SHOW, get_label, LAYOUT_CONTENT_SHOW, \
    LAYOUT_CONTENT_HIDE, X_AXIS_OPTIONS, LOADED_DFS, BAR_X_AXIS_OPTIONS
from apps.OPG001.saving_functions import saved_layouts, delete_layout, save_layout_state, save_layout_to_file, \
    save_layout_to_db, saved_dashboards, save_dashboard_state, save_dashboard_to_file, delete_dashboard


# Contents:
#   MAIN LAYOUT
#       - _generate_layout()
#       - _new_and_delete()
#       - _unlock_new_button()
#   TAB LAYOUT
#       - _change_tab()
#       - _update_num_tiles()
#       - _update_tab_tile()
#   TILE LAYOUT
#       - _switch_tile_tab()
#   CUSTOMIZE TAB
#       - _update_graph_menu()
#   DATA SIDE-MENU
#       - _change_link()
#       - _manage_data_sidemenus()
#       - _highlight_slaved_tiles()
#   SAVING
#       - _save_tile()
#       _ _save_tile()
#       - _save_dashboard()
#   LOADING
#       - _load_tile_layout()
#       - _reset_selected_layout()


# *************************************************MAIN LAYOUT********************************************************

# determine layout on callback
# https://community.plotly.com/t/dash-on-multi-page-site-app-route-flask-to-dash/4582/11
@app.callback(Output('page-content', 'children'),
              [Input('url', 'href')],
              [State('url', 'pathname'), State('url', 'search')])
def _generate_layout(href, pathname, query_string):
    # print('HREF:', href)
    # print('PATHAME:', pathname)
    # print('SEARCH:', query_string)

    if not query_string:
        query_string = '?'

    query_params = dict(parse_qsl(query_string.strip('?')))

    if 'reportName' in query_params and query_params['reportName']:
        return [get_layout_graph(query_params['reportName'])]
    else:
        return [get_layout_dashboard()]


# Handles Resizing of ContentWrapper, uses tab-content-wrapper n-clicks as a throw away output
# takes x,y,z and throw away inputs to trigger when tabs are modified
app.clientside_callback(
    ClientsideFunction(
        namespace='clientside',
        function_name='resizeContentWrapper'
    ),
    Output('tab-content-wrapper', 'n_clicks'),
    [Input({'type': 'dashboard-tab', 'index': ALL}, 'n_clicks'),
     Input({'type': 'dashboard-tab-close', 'index': ALL}, 'n_clicks'),
     Input('tab-add', 'n_clicks')]
)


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
    # disable the NEW button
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
     Input('num-tiles-3', 'data-num-tiles'),
     Input('num-tiles-4', 'data-num-tiles')]
)
def _update_num_tiles(input1, input2, input3):

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    if changed_id == '.':
        raise PreventUpdate

    if 'num-tiles-2' in changed_id:
        result = input1

    elif 'num-tiles-3' in changed_id:
        result = input2

    else:
        result = input3

    return result


# update tab name
@app.callback(
    Output({'type': 'dashboard-tab', 'index': ALL}, 'children'),
    [Input('dashboard-title', 'value')],
    [State('tab-content-wrapper', 'data-active-tab'),
     State({'type': 'dashboard-tab', 'index': ALL}, 'children')]
)
def _update_tab_title(title, active_tab, list_of_children):
    if title == '':
        list_of_children[active_tab] = get_label('Tab')
    else:
        if len(title) > 8:
            title = title[:6] + '...'
        list_of_children[active_tab] = title
    return list_of_children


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
                         customize_content_style_state, layouts_content_style_state, view_state, customize_state,
                         layouts_state):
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
            view_className = 'tile-nav tile-nav--view tile-nav--selected'
            customize_className = 'tile-nav tile-nav--customize'
            layouts_className = 'tile-nav tile-nav--layout'

        # if customize button was pressed, display customize content and set customize button as selected
        elif '"type":"tile-customize"}.n_clicks' in changed_id:
            # protect against spam clicking
            if customize_content_style_state == CUSTOMIZE_CONTENT_SHOW:
                raise PreventUpdate
            view_content_style = VIEW_CONTENT_HIDE
            customize_content_style = CUSTOMIZE_CONTENT_SHOW
            layouts_content_style = LAYOUT_CONTENT_HIDE
            view_className = 'tile-nav tile-nav--view'
            customize_className = 'tile-nav tile-nav--customize tile-nav--selected'
            # if the main layout was updated by DELETE or NEW or page loaded (meaning changed_id == '.'), prevent update
            layouts_className = 'tile-nav tile-nav--layout'
            # if layouts button was pressed, display layouts content and set layouts button as selected

        elif '"type":"tile-layouts"}.n_clicks' in changed_id:
            # protect against spam clicking
            if layouts_content_style_state == LAYOUT_CONTENT_SHOW:
                raise PreventUpdate
            view_content_style = VIEW_CONTENT_HIDE
            customize_content_style = CUSTOMIZE_CONTENT_HIDE
            layouts_content_style = LAYOUT_CONTENT_SHOW
            view_className = 'tile-nav tile-nav--view'
            customize_className = 'tile-nav tile-nav--customize'
            layouts_className = 'tile-nav tile-nav--layout tile-nav--selected'

        # if the main layout was updated by DELETE or NEW or page loaded (meaning changed_id == '.'), prevent update
        else:
            raise PreventUpdate

        return view_content_style, customize_content_style, layouts_content_style, view_className, layouts_className, \
               customize_className


# ************************************************CUSTOMIZE TAB*******************************************************

# update graph menu to match selected graph type
for x in range(4):
    @app.callback(
        [Output({'type': 'div-graph-options', 'index': x}, 'children'),
         Output({'type': 'update-graph-trigger', 'index': x}, 'data-graph_menu_trigger'),
         Output({'type': 'update-graph-trigger', 'index': x}, 'data-graph_menu_table_trigger')],
        [Input({'type': 'graph-menu-trigger', 'index': x}, 'data-'),
         Input({'type': 'graph-type-dropdown', 'index': x}, 'value'),
         Input({'type': 'tile-link', 'index': x}, 'className')],
        [State({'type': 'div-graph-options', 'index': x}, 'children'),
         State({'type': 'data-set', 'index': x}, 'value'),
         State({'type': 'data-set', 'index': 4}, 'value')]
    )
    def _update_graph_menu(gm_trigger, selected_graph_type, link_state, graph_options_state, df_name, master_df_name):
        """
        :param selected_graph_type: Selected graph type, ie. 'bar', 'line', etc.
        :param graph_options_state: State of the current graph options div
        :param input_tiles: List of the states of the classNames of all existing tiles
        :return: Graph menu corresponding to selected graph type
        """
        changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

        # if link state has changed from linked --> unlinked the data has not changed, prevent update
        if '"type":"tile-link"}.className' in changed_id and link_state == 'fa fa-unlink':
            raise PreventUpdate

        # if link state from unlinked --> linked and the data set has not changed, don't update menu, still update graph
        if '"type":"tile-link"}.className' in changed_id and link_state == 'fa fa-link' and df_name == master_df_name:
            return no_update, 1, no_update

        # if graph menu trigger has value 'tile closed' then a tile was closed, don't update menu, still update table
        if 'graph-menu-trigger"}.data-' in changed_id and gm_trigger == 'tile closed':
            return no_update, no_update, 1

        # if changed id == '.' and the graph menu already exists, prevent update
        if changed_id == '.' and graph_options_state:
            raise PreventUpdate

        if link_state == 'fa fa-link':
            df_name = master_df_name

        tile = int(dash.callback_context.inputs_list[0]['id']['index'])

        # apply graph selection and generate menu
        if selected_graph_type == 'Line':
            menu = get_line_graph_menu(tile=tile, x=X_AXIS_OPTIONS[0], y=LOADED_DFS[df_name].DATA_OPTIONS[0],
                                       measure_type=LOADED_DFS[df_name].MEASURE_TYPE_OPTIONS[0], df_name=df_name)

        elif selected_graph_type == 'Bar':
            menu = get_bar_graph_menu(tile=tile, x=BAR_X_AXIS_OPTIONS[0], y=LOADED_DFS[df_name].DATA_OPTIONS[0],
                                      measure_type=LOADED_DFS[df_name].MEASURE_TYPE_OPTIONS[0], df_name=df_name)

        elif selected_graph_type == 'Scatter':
            menu = get_scatter_graph_menu(tile=tile, x=X_AXIS_OPTIONS[0], y=LOADED_DFS[df_name].DATA_OPTIONS[0],
                                          measure_type=LOADED_DFS[df_name].MEASURE_TYPE_OPTIONS[0], df_name=df_name)

        elif selected_graph_type == 'Table':
            menu = get_table_graph_menu(tile=tile, number_of_columns=15)

        elif selected_graph_type == 'Box Plot':
            menu = get_box_plot_menu(tile=tile, axis_measure=LOADED_DFS[df_name].MEASURE_TYPE_OPTIONS[0],
                                     graphed_variables=LOADED_DFS[df_name].DATA_OPTIONS[0],
                                     graph_orientation='Horizontal', df_name=df_name, show_data_points=[])

        else:
            raise PreventUpdate

        if '"type":"tile-link"}.className' in changed_id or 'graph-menu-trigger"}.data-' in changed_id:
            update_graph_trigger = 1
        else:
            update_graph_trigger = no_update

        return menu, update_graph_trigger, no_update


# ************************************************DATA SIDE-MENU******************************************************

# change link button appearance
@app.callback(
    Output({'type': 'tile-link', 'index': MATCH}, 'className'),
    [Input({'type': 'select-layout-dropdown', 'index': MATCH}, 'value'),
     Input({'type': 'tile-link', 'index': MATCH}, 'n_clicks')],
    [State({'type': 'tile-link', 'index': MATCH}, 'className')]
)
def _change_link(selected_layout, _link_clicks, link_state):
    """
    :param _link_clicks: Detects the user clicking the link/unlink icon
    :param link_state: State of the link/unlink icon
    :return: New state of the link/unlink icon
    """
    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    # if link button was not pressed and layout was not selected, do not update
    if '.' == changed_id:
        raise PreventUpdate

    if '"type":"select-layout-dropdown"}.value' in changed_id:
        if link_state == 'fa fa-link':
            link_state = 'fa fa-unlink'
        else:
            raise PreventUpdate

    if '"type":"tile-link"}.n_clicks' in changed_id:
        # if link button was pressed, toggle the link icon linked <--> unlinked
        link_state = 'fa fa-unlink' if link_state == 'fa fa-link' else 'fa fa-link'

    return link_state


# manage data sidemenu appearance and content
@app.callback(
    [Output({'type': 'data-tile', 'index': 0}, 'children'),
     Output({'type': 'data-tile', 'index': 1}, 'children'),
     Output({'type': 'data-tile', 'index': 2}, 'children'),
     Output({'type': 'data-tile', 'index': 3}, 'children'),
     Output({'type': 'data-tile', 'index': 4}, 'children'),
     Output({'type': 'data-tile', 'index': 0}, 'style'),
     Output({'type': 'data-tile', 'index': 1}, 'style'),
     Output({'type': 'data-tile', 'index': 2}, 'style'),
     Output({'type': 'data-tile', 'index': 3}, 'style'),
     Output({'type': 'data-tile', 'index': 4}, 'style'),
     Output({'type': 'graph-menu-trigger', 'index': 0}, 'data-'),
     Output({'type': 'graph-menu-trigger', 'index': 1}, 'data-'),
     Output({'type': 'graph-menu-trigger', 'index': 2}, 'data-'),
     Output({'type': 'graph-menu-trigger', 'index': 3}, 'data-')],
    [Input('tile-closed-trigger', 'data-'),
     Input('select-dashboard-dropdown', 'value'),
     Input({'type': 'tile-link', 'index': ALL}, 'className'),
     Input({'type': 'select-layout-dropdown', 'index': ALL}, 'value'),
     Input({'type': 'tile-data', 'index': ALL}, 'n_clicks'),
     Input({'type': 'data-menu-close', 'index': ALL}, 'n_clicks'),
     Input({'type': 'data-set', 'index': 0}, 'value'),
     Input({'type': 'data-set', 'index': 1}, 'value'),
     Input({'type': 'data-set', 'index': 2}, 'value'),
     Input({'type': 'data-set', 'index': 3}, 'value'),
     Input({'type': 'data-set', 'index': 4}, 'value')],
    [State({'type': 'data-tile', 'index': ALL}, 'children'),
     State({'type': 'data-tile', 'index': ALL}, 'style')]
)
def _manage_data_sidemenus(closed_tile, loaded_dashboard, links_style, selected_layout, data_clicks, data_close_clicks,
                           df_name_0, df_name_1, df_name_2, df_name_3, df_name_4, data_states, sidemenu_style_states):
    """
    :param closed_tile: Detects when a tile has been deleted and encodes the index of the deleted tile
    param links_style: State of all link/unlink icons and detects user clicking a link icon
    :param data_states: State of all data side-menus
    :return: Data side-menus for all 5 side-menus
    """

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    # if changed id == '.' due to NEW being requested, preserve data menu display.
    if changed_id == '.':
        raise PreventUpdate

    # if 'tile-data' in changed id but n_clicks == 0, meaning a tile was created from blank display, prevent update
    if '{"index":0,"type":"tile-data"}.n_clicks' == changed_id and not data_clicks[0]:
        raise PreventUpdate

    # initialize return variables, data is NONE and sidemenus are hidden by default
    data = [None] * 5
    sidemenu_styles = [DATA_CONTENT_HIDE] * 5
    graph_triggers = [no_update] * 5

    # if 'data-menu-close' or 'select-dashboard-dropdown' requested, close all data menus
    if 'data-menu-close' in changed_id or 'select-dashboard-dropdown' in changed_id:
        pass

    # if 'tile-closed-trigger' requested
    elif 'tile-closed-trigger.data-' == changed_id:
        # trigger graph-menu-trigger
        graph_triggers[int(closed_tile)] = 'tile closed'
        # shuffle data tiles
        data_copy = copy.deepcopy(data_states)
        flag = False
        for i in range(4):
            if i == int(closed_tile):
                flag = True
            if flag and not i == 3:
                data[i] = change_index(data_copy[i + 1], i)
        # if a data menu is open and the only tile was not deleted, select the new open data menu
        if sidemenu_style_states.count(DATA_CONTENT_SHOW) > 0 and len(links_style) != 0:
            active_tile = sidemenu_style_states.index(DATA_CONTENT_SHOW)
            # if the master data menu is active and there are any linked tiles, the master data menu stays open
            if active_tile == 4 and links_style.count('fa fa-link') > 0:
                sidemenu_styles[4] = DATA_CONTENT_SHOW
            # else, the master data menu is not active while any linked tiles exist
            else:
                deleted_tile = int(closed_tile)
                # if the master data menu is active and there are no linked tiles, the linked tile was deleted
                if active_tile == 4:
                    active_tile = deleted_tile
                if deleted_tile == active_tile:
                    if active_tile == len(links_style):
                        new_active_tile = active_tile - 1
                    else:
                        new_active_tile = active_tile
                elif deleted_tile > active_tile:
                    new_active_tile = active_tile
                else:
                    new_active_tile = active_tile - 1
                if links_style[new_active_tile] == 'fa fa-link':
                    sidemenu_styles[4] = DATA_CONTENT_SHOW
                else:
                    sidemenu_styles[new_active_tile] = DATA_CONTENT_SHOW

    # elif 'data-set' in changed id, reset data tile with new df set as active, keep shown, and trigger graph update
    elif '"type":"data-set"}.value' in changed_id:
        changed_index = int(search(r'\d+', changed_id).group())
        df_names = [df_name_0, df_name_1, df_name_2, df_name_3, df_name_4]
        df_name = df_names[changed_index]
        data[changed_index] = get_data_menu(changed_index, df_name)
        sidemenu_styles[changed_index] = DATA_CONTENT_SHOW
        # trigger update for all tiles that are linked to the active data menu
        if changed_index == 4:
            for i in range(len(links_style)):
                if links_style[i] == 'fa fa-link':
                    graph_triggers[i] = df_name
        else:
            graph_triggers[changed_index] = df_name

    # else, 'data', 'tile-link', or 'select-layout' requested
    else:
        changed_index = int(search(r'\d+', changed_id).group())
        # if 'tile-link' requested
        if '"type":"tile-link"}.className' in changed_id:
            # if linked --> unlinked: copy master tile data to unique tile data
            if links_style[changed_index] == 'fa fa-unlink':
                master_copy = copy.deepcopy(data_states[4])
                data[changed_index] = change_index(master_copy, changed_index)
        # if tile is slaved to master and a layout was not selected, display master data
        if links_style[changed_index] == 'fa fa-link' and '"type":"select-layout-dropdown"}.value' not in changed_id:
            # if 'data' requested or a data menu is already open, display master data
            if '"type":"tile-data"}.n_clicks' in changed_id or sidemenu_style_states.count(DATA_CONTENT_SHOW) > 0:
                sidemenu_styles[4] = DATA_CONTENT_SHOW
        # if tile is not linked to master or a layout was selected, display unique data side-menu
        else:
            # if 'data' requested or a data menu is already open, display tile data
            if '"type":"tile-data"}.n_clicks' in changed_id or sidemenu_style_states.count(DATA_CONTENT_SHOW) > 0:
                sidemenu_styles[changed_index] = DATA_CONTENT_SHOW

    # determine returns
    for i in range(5):
        # if the data was not changed, do not update
        if data[i] is None:
            data[i] = no_update
        # if the style of a data tile has not changed, do not update
        if sidemenu_styles[i] == sidemenu_style_states[i]:
            # for all tiles besides master data tile do not update if style has not changed
            if i != 4:
                sidemenu_styles[i] = no_update
            # if master data is SHOWN, do not prevent update to force trigger highlight tiles callback
            elif sidemenu_styles[4] != DATA_CONTENT_SHOW:
                sidemenu_styles[4] = no_update

    return (data[0], data[1], data[2], data[3], data[4],
            sidemenu_styles[0], sidemenu_styles[1], sidemenu_styles[2], sidemenu_styles[3], sidemenu_styles[4],
            graph_triggers[0], graph_triggers[1], graph_triggers[2], graph_triggers[3])


# highlight tiles slaved to displayed data sidebar
for x in range(4):
    @app.callback(
        Output({'type': 'tile', 'index': x}, 'className'),
        [Input({'type': 'data-tile', 'index': ALL}, 'style')],
        [State({'type': 'data-tile', 'index': x}, 'style'),
         State({'type': 'data-tile', 'index': 4}, 'style'),
         State({'type': 'tile-link', 'index': x}, 'className')]
    )
    def _highlight_slaved_tiles(sidebar_styles, sidebar_style, master_sidebar_style, link_state):
        """
        :param _sidebar_styles: Detects hiding/showing of data side-menus
        :param sidebar_style: State of the style of the data side-menu
        :param master_sidebar_style: State of the style of the master data side-menu
        :param link_state: State of the link/unlink icon
        :return: Highlights tiles slaved to the displayed date side-menu
        """
        if sidebar_style == DATA_CONTENT_SHOW or (
                master_sidebar_style == DATA_CONTENT_SHOW and link_state == 'fa fa-link'):
            tile_class = 'tile-highlight'
        else:
            tile_class = 'tile-container'

        return tile_class


# *************************************************TILE SAVING********************************************************

# manage tile saves trigger
@app.callback(
    Output('tile-save-trigger-wrapper', 'children'),
    [Input({'type': 'save-button', 'index': ALL}, 'n_clicks'),
     Input({'type': 'confirm-delete-button', 'index': ALL}, 'n_clicks')]
)
def _manage_tile_saves_trigger(save_clicks, delete_clicks):
    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    if changed_id == '.':
        raise PreventUpdate

    changed_index = int(search(r'\d+', changed_id).group())

    # if 'save-button' in changed id while its n_clicks == 0, do not update
    if '"type":"save-button"}.n_clicks' in changed_id and save_clicks[changed_index] == 0:
        raise PreventUpdate

    # if 'delete-button' in changed id while its n_clicks == 0, do not update
    if '"type":"confirm-delete-button"}.n_clicks' in changed_id and delete_clicks[changed_index] == 0:
        raise PreventUpdate

    if 'save-button' in changed_id:
        text = "save"
    else:
        text = "delete"
    children = dcc.Dropdown(
        id={'type': 'tile-save-trigger', 'index': changed_index},
        value=text)

    return children


# Tile saving/save deleting
for y in range(0, 4):
    @app.callback(
        # LAYOUT components
        [Output({'type': 'save-message', 'index': y}, 'children'),
         Output({'type': 'set-dropdown-options-trigger', 'index': y}, 'data-tile_saving'),
         Output({'type': 'delete-layout-dropdown', 'index': y}, 'value')],
        [Input({'type': 'tile-save-trigger', 'index': y}, 'value')],
        [State({'type': 'delete-layout-dropdown', 'index': y}, 'value'),
         # Tile features
         State({'type': 'tile-title', 'index': y}, 'value'),
         State({'type': 'tile-link', 'index': y}, 'className'),
         State({'type': 'graph-type-dropdown', 'index': y}, 'value'),
         State({'type': 'args-value: {}'.replace("{}", str(y)), 'index': ALL}, 'value'),
         # Data set states
         State({'type': 'data-set', 'index': y}, 'value'),
         State({'type': 'data-set', 'index': 4}, 'value'),
         # master data menu states
         State({'type': 'start-year-input', 'index': 4}, 'value'),
         State({'type': 'end-year-input', 'index': 4}, 'value'),
         State({'type': 'hierarchy-toggle', 'index': 4}, 'value'),
         State({'type': 'hierarchy_level_dropdown', 'index': 4}, 'value'),
         State({'type': 'hierarchy_display_button', 'index': 4}, 'children'),
         State({'type': 'graph_children_toggle', 'index': 4}, 'value'),
         State({'type': 'fiscal-year-toggle', 'index': 4}, 'value'),
         State({'type': 'radio-timeframe', 'index': 4}, 'value'),
         State({'type': 'start-secondary-input', 'index': 4}, 'value'),
         State({'type': 'end-secondary-input', 'index': 4}, 'value'),
         State({'type': 'num-periods', 'index': 4}, 'value'),
         State({'type': 'period-type', 'index': 4}, 'value'),
         State({'type': 'start-year-input', 'index': 4}, 'name'),
         # tile data menu states
         State({'type': 'start-year-input', 'index': y}, 'value'),
         State({'type': 'end-year-input', 'index': y}, 'value'),
         State({'type': 'hierarchy-toggle', 'index': y}, 'value'),
         State({'type': 'hierarchy_level_dropdown', 'index': y}, 'value'),
         State({'type': 'hierarchy_display_button', 'index': y}, 'children'),
         State({'type': 'graph_children_toggle', 'index': y}, 'value'),
         State({'type': 'fiscal-year-toggle', 'index': y}, 'value'),
         State({'type': 'radio-timeframe', 'index': y}, 'value'),
         State({'type': 'start-secondary-input', 'index': y}, 'value'),
         State({'type': 'end-secondary-input', 'index': y}, 'value'),
         State({'type': 'num-periods', 'index': y}, 'value'),
         State({'type': 'period-type', 'index': y}, 'value'),
         State({'type': 'start-year-input', 'index': y}, 'name')]
    )
    def _manage_tile_saves(trigger, remove_layout, graph_title, link_state, graph_type, args_list, df_name,
                           master_df_name, master_year_start, master_year_end, master_hierarchy_toggle,
                           master_hierarchy_level_dropdown, master_state_of_display, master_graph_children_toggle,
                           master_fiscal_toggle, master_input_method, master_secondary_start, master_secondary_end,
                           master_x_time_period, master_period_type, master_tab, year_start, year_end, hierarchy_toggle,
                           hierarchy_level_dropdown, state_of_display, graph_children_toggle, fiscal_toggle,
                           input_method, secondary_start, secondary_end, x_time_period, period_type, tab):

        if 'save' not in trigger and 'delete' not in trigger:
            raise PreventUpdate

        if link_state == 'fa fa-link':
            fiscal_toggle = master_fiscal_toggle
            year_start = master_year_start
            year_end = master_year_end
            secondary_start = master_secondary_start
            secondary_end = master_secondary_end
            x_time_period = master_x_time_period
            period_type = master_period_type
            input_method = master_input_method
            hierarchy_toggle = master_hierarchy_toggle
            hierarchy_level_dropdown = master_hierarchy_level_dropdown
            state_of_display = master_state_of_display
            tab = master_tab
            df_name = master_df_name
            graph_children_toggle = master_graph_children_toggle

        if type(state_of_display) == dict:
            state_of_display = [state_of_display]

        if 'save' in trigger:

            delete_dropdown_val = no_update

            # if tile is untitled, prevent updates but return save message
            if graph_title == '':
                save_message = get_label('Tiles require a title to be saved')
                update_options_trigger = no_update

            # if a saved layout with the selected title already exists, prevent updates but return save message
            elif graph_title in saved_layouts:
                save_message = get_label('A saved tile with this title already exists')
                update_options_trigger = no_update

            # else, title is valid to be saved
            else:
                elements_to_save = {'Graph Type': graph_type,
                                    'Args List': args_list,
                                    'Fiscal Toggle': fiscal_toggle,
                                    'Timeframe': input_method,
                                    'Num Periods': x_time_period,
                                    'Period Type': period_type,
                                    'Hierarchy Toggle': hierarchy_toggle,
                                    'Level Value': hierarchy_level_dropdown,
                                    'Data Set': df_name,
                                    'Graph All Toggle': graph_children_toggle,
                                    'State of Display': state_of_display}
                # if input method is 'select-range', add the states of the select range inputs
                if input_method == 'select-range':
                    elements_to_save['Date Tab'] = tab
                    elements_to_save['Start Year'] = year_start
                    elements_to_save['End Year'] = year_end
                    elements_to_save['Start Secondary'] = secondary_start
                    elements_to_save['End Secondary'] = secondary_end

                # calls the save_graph_state function to save the graph to the sessions dictionary
                save_layout_state(graph_title, elements_to_save)
                # saves the graph title and layout to the file where you are storing all of the saved layouts
                save_layout_to_file(saved_layouts)
                # saves the graph layout to the database
                save_layout_to_db(graph_title)

                save_message = get_label('The tile has been saved')
                update_options_trigger = 'trigger'

        # If a layout has been selected to delete and the confirm delete button has been pressed, delete the layout
        elif 'delete' in trigger and remove_layout != '':
            # calls the delete_layout function that removes the selected layout from the saved layouts file
            delete_layout(remove_layout, saved_layouts)

            save_message = ''
            update_options_trigger = 'trigger'
            delete_dropdown_val = ''

        # else, 'delete' in trigger while no layout to delete was selected, prevent updates, clear save message
        else:
            save_message = ''
            update_options_trigger = no_update
            delete_dropdown_val = no_update

        return save_message, update_options_trigger, delete_dropdown_val


@app.callback(
    [Output({'type': 'select-layout-dropdown', 'index': ALL}, 'options'),
     Output({'type': 'delete-layout-dropdown', 'index': ALL}, 'options')],
    [Input({'type': 'set-dropdown-options-trigger', 'index': ALL}, 'data-tile_saving'),
     Input({'type': 'set-dropdown-options-trigger', 'index': 0}, 'data-dashboard_saving')],
    [State({'type': 'tile-link', 'index': ALL}, 'className')]
)
def _save_tile(tile_saving_trigger, dashboard_saving_trigger, links):

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    if changed_id == '.':
        raise PreventUpdate

    return [[{'label': key, 'value': key} for key in saved_layouts]] * len(links), [
        [{'label': key, 'value': key} for key in saved_layouts]] * len(links)


# **********************************************DASHBOARD SAVING******************************************************

# dashboard saving
@app.callback(
    [Output('dashboard-save-symbol', 'className'),
     Output('dashboard-save-error-tooltip', 'children'),
     Output('delete-dashboard', 'options'),
     Output('select-dashboard-dropdown', 'options'),
     Output('delete-dashboard', 'value'),
     Output({'type': 'set-dropdown-options-trigger', 'index': 0}, 'data-dashboard_saving')],
    [Input('button-save-dashboard', 'n_clicks'),
     Input('confirm-delete-dashboard', 'n_clicks')],
    # title of dashboard requested to be deleted
    [State('delete-dashboard', 'value'),
     # dashboard info
     State('dashboard-title', 'value'),
     # tile info
     State({'type': 'tile-title', 'index': ALL}, 'value'),
     State({'type': 'tile-link', 'index': ALL}, 'className'),
     State({'type': 'graph-type-dropdown', 'index': ALL}, 'value'),
     State({'type': 'args-value: {}'.replace("{}", str(0)), 'index': ALL}, 'value'),
     State({'type': 'args-value: {}'.replace("{}", str(1)), 'index': ALL}, 'value'),
     State({'type': 'args-value: {}'.replace("{}", str(2)), 'index': ALL}, 'value'),
     State({'type': 'args-value: {}'.replace("{}", str(3)), 'index': ALL}, 'value'),
     # data sets
     State({'type': 'data-set', 'index': 0}, 'value'),
     State({'type': 'data-set', 'index': 1}, 'value'),
     State({'type': 'data-set', 'index': 2}, 'value'),
     State({'type': 'data-set', 'index': 3}, 'value'),
     State({'type': 'data-set', 'index': 4}, 'value'),
     # start years
     State({'type': 'start-year-input', 'index': 0}, 'value'),
     State({'type': 'start-year-input', 'index': 1}, 'value'),
     State({'type': 'start-year-input', 'index': 2}, 'value'),
     State({'type': 'start-year-input', 'index': 3}, 'value'),
     State({'type': 'start-year-input', 'index': 4}, 'value'),
     # end years
     State({'type': 'end-year-input', 'index': 0}, 'value'),
     State({'type': 'end-year-input', 'index': 1}, 'value'),
     State({'type': 'end-year-input', 'index': 2}, 'value'),
     State({'type': 'end-year-input', 'index': 3}, 'value'),
     State({'type': 'end-year-input', 'index': 4}, 'value'),
     # hierarchy toggles
     State({'type': 'hierarchy-toggle', 'index': 0}, 'value'),
     State({'type': 'hierarchy-toggle', 'index': 1}, 'value'),
     State({'type': 'hierarchy-toggle', 'index': 2}, 'value'),
     State({'type': 'hierarchy-toggle', 'index': 3}, 'value'),
     State({'type': 'hierarchy-toggle', 'index': 4}, 'value'),
     # graph children toggles
     State({'type': 'graph_children_toggle', 'index': 0}, 'value'),
     State({'type': 'graph_children_toggle', 'index': 1}, 'value'),
     State({'type': 'graph_children_toggle', 'index': 2}, 'value'),
     State({'type': 'graph_children_toggle', 'index': 3}, 'value'),
     State({'type': 'graph_children_toggle', 'index': 4}, 'value'),
     # hierarchy level dropdown values
     State({'type': 'hierarchy_level_dropdown', 'index': 0}, 'value'),
     State({'type': 'hierarchy_level_dropdown', 'index': 1}, 'value'),
     State({'type': 'hierarchy_level_dropdown', 'index': 2}, 'value'),
     State({'type': 'hierarchy_level_dropdown', 'index': 3}, 'value'),
     State({'type': 'hierarchy_level_dropdown', 'index': 4}, 'value'),
     # hieararchy display paths children
     State({'type': 'hierarchy_display_button', 'index': 0}, 'children'),
     State({'type': 'hierarchy_display_button', 'index': 1}, 'children'),
     State({'type': 'hierarchy_display_button', 'index': 2}, 'children'),
     State({'type': 'hierarchy_display_button', 'index': 3}, 'children'),
     State({'type': 'hierarchy_display_button', 'index': 4}, 'children'),
     # Fiscal year toggle
     State({'type': 'fiscal-year-toggle', 'index': 0}, 'value'),
     State({'type': 'fiscal-year-toggle', 'index': 1}, 'value'),
     State({'type': 'fiscal-year-toggle', 'index': 2}, 'value'),
     State({'type': 'fiscal-year-toggle', 'index': 3}, 'value'),
     State({'type': 'fiscal-year-toggle', 'index': 4}, 'value'),
     # radio timeframes
     State({'type': 'radio-timeframe', 'index': 0}, 'value'),
     State({'type': 'radio-timeframe', 'index': 1}, 'value'),
     State({'type': 'radio-timeframe', 'index': 2}, 'value'),
     State({'type': 'radio-timeframe', 'index': 3}, 'value'),
     State({'type': 'radio-timeframe', 'index': 4}, 'value'),
     # start secondary values
     State({'type': 'start-secondary-input', 'index': 0}, 'value'),
     State({'type': 'start-secondary-input', 'index': 1}, 'value'),
     State({'type': 'start-secondary-input', 'index': 2}, 'value'),
     State({'type': 'start-secondary-input', 'index': 3}, 'value'),
     State({'type': 'start-secondary-input', 'index': 4}, 'value'),
     # end secondary values
     State({'type': 'end-secondary-input', 'index': 0}, 'value'),
     State({'type': 'end-secondary-input', 'index': 1}, 'value'),
     State({'type': 'end-secondary-input', 'index': 2}, 'value'),
     State({'type': 'end-secondary-input', 'index': 3}, 'value'),
     State({'type': 'end-secondary-input', 'index': 4}, 'value'),
     # num periods values
     State({'type': 'num-periods', 'index': 0}, 'value'),
     State({'type': 'num-periods', 'index': 1}, 'value'),
     State({'type': 'num-periods', 'index': 2}, 'value'),
     State({'type': 'num-periods', 'index': 3}, 'value'),
     State({'type': 'num-periods', 'index': 4}, 'value'),
     # period types
     State({'type': 'period-type', 'index': 0}, 'value'),
     State({'type': 'period-type', 'index': 1}, 'value'),
     State({'type': 'period-type', 'index': 2}, 'value'),
     State({'type': 'period-type', 'index': 3}, 'value'),
     State({'type': 'period-type', 'index': 4}, 'value'),
     # select-range tabs
     State({'type': 'start-year-input', 'index': 0}, 'name'),
     State({'type': 'start-year-input', 'index': 1}, 'name'),
     State({'type': 'start-year-input', 'index': 2}, 'name'),
     State({'type': 'start-year-input', 'index': 3}, 'name'),
     State({'type': 'start-year-input', 'index': 4}, 'name')]
)
def save_dashboard(save_clicks, delete_clicks, remove_dashboard, dashboard_title, tile_titles, links, graph_types,
                   args_list_0, args_list_1, args_list_2, args_list_3,
                   df_name_0, df_name_1, df_name_2, df_name_3, df_name4,
                   start_year_0, start_year_1, start_year_2, start_year_3, start_year_4,
                   end_year_0, end_year_1, end_year_2, end_year_3, end_year_4,
                   hierarchy_toggle_0, hierarchy_toggle_1, hierarchy_toggle_2, hierarchy_toggle_3, hierarchy_toggle_4,
                   graph_all_toggle_0, graph_all_toggle_1, graph_all_toggle_2, graph_all_toggle_3, graph_all_toggle_4,
                   level_value_0, level_value_1, level_value_2, level_value_3, level_value_4,
                   button_path_0, button_path_1, button_path_2, button_path_3, button_path_4,
                   fiscal_toggle_0, fiscal_toggle_1, fiscal_toggle_2, fiscal_toggle_3, fiscal_toggle_4,
                   timeframe_0, timeframe_1, timeframe_2, timeframe_3, timeframe_4,
                   start_secondary_0, start_secondary_1, start_secondary_2, start_secondary_3, start_secondary_4,
                   end_secondary_0, end_secondary_1, end_secondary_2, end_secondary_3, end_secondary_4,
                   num_periods_0, num_periods_1, num_periods_2, num_periods_3, num_periods_4,
                   period_type_0, period_type_1, period_type_2, period_type_3, period_type_4,
                   date_tab_0, date_tab_1, date_tab_2, date_tab_3, date_tab_4):

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    if changed_id == '.':
        raise PreventUpdate

    update_options_trigger = no_update

    # if dashboard save requested
    if 'button-save-dashboard' in changed_id:

        delete_dropdown_val = no_update

        for idx, tile_title in enumerate(tile_titles):
            if tile_title == '':
                tile_titles[idx] = dashboard_title + '-' + str(idx + 1)

        if dashboard_title == '':
            save_error_tooltip = get_label('Dashboards require a title to be saved')
            save_symbol = 'fa fa-ban'

        elif len(links) == 0:
            save_error_tooltip = get_label('Dashboard must not be empty')
            save_symbol = 'fa fa-ban'

        elif dashboard_title in saved_dashboards:
            save_error_tooltip = get_label('A saved dashboard with this title already exists')
            save_symbol = 'fa fa-ban'

        elif any(x in saved_layouts for x in tile_titles):
            save_error_tooltip = get_label('Saved tiles already exist for') + ': '
            conflicting_titles = [i for i in tile_titles if i in saved_layouts]
            for idx, conflicting_title in enumerate(conflicting_titles):
                save_error_tooltip += '\'' + conflicting_title + '\''
                if idx != (len(conflicting_titles) - 1):
                    save_error_tooltip += ', '
            save_symbol = 'fa fa-ban'

        else:

            df_names = [df_name_0, df_name_1, df_name_2, df_name_3, df_name4]

            start_years = [start_year_0, start_year_1, start_year_2, start_year_3, start_year_4]

            end_years = [end_year_0, end_year_1, end_year_2, end_year_3, end_year_4]

            hierarchy_toggles = [hierarchy_toggle_0, hierarchy_toggle_1, hierarchy_toggle_2, hierarchy_toggle_3,
                                 hierarchy_toggle_4]

            graph_all_toggles = [graph_all_toggle_0, graph_all_toggle_1, graph_all_toggle_2, graph_all_toggle_3,
                                 graph_all_toggle_4]

            level_values = [level_value_0, level_value_1, level_value_2, level_value_3, level_value_4]

            button_paths = [button_path_0, button_path_1, button_path_2, button_path_3, button_path_4]

            fiscal_toggles = [fiscal_toggle_0, fiscal_toggle_1, fiscal_toggle_2, fiscal_toggle_3, fiscal_toggle_4]

            timeframes = [timeframe_0, timeframe_1, timeframe_2, timeframe_3, timeframe_4]

            start_secondaries = [start_secondary_0, start_secondary_1, start_secondary_2, start_secondary_3,
                                 start_secondary_4]

            end_secondaries = [end_secondary_0, end_secondary_1, end_secondary_2, end_secondary_3, end_secondary_4]

            num_periods = [num_periods_0, num_periods_1, num_periods_2, num_periods_3, num_periods_4]

            period_types = [period_type_0, period_type_1, period_type_2, period_type_3, period_type_4]

            date_tabs = [date_tab_0, date_tab_1, date_tab_2, date_tab_3, date_tab_4]

            saves = {}

            # if any tiles are linked, save the master data menu
            if links.count('fa fa-link') > 0:
                master_data = {
                    'Fiscal Toggle': fiscal_toggles[4],
                    'Timeframe': timeframes[4],
                    'Num Periods': num_periods[4],
                    'Hierarchy Toggle': hierarchy_toggles[4],
                    'Period Type': period_types[4],
                    'Level Value': level_values[4],
                    'Data Set': df_names[4],
                    'Graph All Toggle': graph_all_toggles[4],
                    'State of Display': button_paths[4]}

                # if input method is 'select-range', add the states of the select range inputs
                if timeframes[4] == 'select-range':
                    master_data['Date Tab'] = date_tabs[4]
                    master_data['Start Year'] = start_years[4]
                    master_data['End Year'] = end_years[4]
                    master_data['Start Secondary'] = start_secondaries[4]
                    master_data['End Secondary'] = end_secondaries[4]

                saves['Master Data'] = master_data

            for i in range(len(links)):

                if i == 0:
                    args_list = args_list_0
                elif i == 1:
                    args_list = args_list_1
                elif i == 2:
                    args_list = args_list_2
                else:
                    args_list = args_list_3

                if type(button_paths[i]) == dict:
                    button_paths[i] = [button_paths[i]]

                tile_save = {
                    'Tile Title': tile_titles[i],
                    'Tile Content': {
                        'Link': links[i],
                        'Graph Type': graph_types[i],
                        'Args List': args_list}}

                # if tile is unlinked, save data menu
                if links[i] == 'fa fa-unlink':
                    tile_data_content = {
                        'Fiscal Toggle': fiscal_toggles[i],
                        'Timeframe': timeframes[i],
                        'Num Periods': num_periods[i],
                        'Hierarchy Toggle': hierarchy_toggles[i],
                        'Period Type': period_types[i],
                        'Level Value': level_values[i],
                        'Data Set': df_names[i],
                        'Graph All Toggle': graph_all_toggles[i],
                        'State of Display': button_paths[i]
                    }

                    # if input method is 'select-range', add the states of the select range inputs
                    if timeframes[i] == 'select-range':
                        tile_data_content['Date Tab'] = date_tabs[i]
                        tile_data_content['Start Year'] = start_years[i]
                        tile_data_content['End Year'] = end_years[i]
                        tile_data_content['Start Secondary'] = start_secondaries[i]
                        tile_data_content['End Secondary'] = end_secondaries[i]

                    tile_save['Data Content'] = tile_data_content
                    tile_data = tile_data_content

                else:
                    tile_data = saves['Master Data']

                saves['Tile ' + str(i)] = tile_save

                # save tile to file
                save_layout_state(tile_titles[i], {'Graph Type': graph_types[i], 'Args List': args_list, **tile_data})
                save_layout_to_file(saved_layouts)
                save_layout_to_db(tile_titles[i])

            # save dashboard to file
            save_dashboard_state(dashboard_title, saves)
            save_dashboard_to_file(saved_dashboards)

            save_error_tooltip = ''
            update_options_trigger = 'trigger'
            save_symbol = 'fa fa-check'

    # else, 'confirm-delete-dashboard' requested
    else:

        if remove_dashboard != '':
            delete_dashboard(remove_dashboard, saved_dashboards)
            update_options_trigger = 'trigger'

        save_error_tooltip = delete_dropdown_val = save_symbol = ''

    options = [{'label': key, 'value': key} for key in saved_dashboards]

    return save_symbol, save_error_tooltip, options, options, delete_dropdown_val, update_options_trigger


# **************************************************LOADING********************************************************

def load_graph_menu(graph_type, tile, df_name, args_list):
    if graph_type == 'Line' or graph_type == 'Scatter' or graph_type == 'Bar':
        x = args_list[0]
        measure_type = args_list[1]
        y = args_list[2]
        if graph_type == 'Line':
            graph_menu = get_line_graph_menu(tile=tile, x=x, y=y, measure_type=measure_type, df_name=df_name)
        elif graph_type == 'Scatter':
            graph_menu = get_scatter_graph_menu(tile=tile, x=x, y=y, measure_type=measure_type, df_name=df_name)
        else:
            graph_menu = get_bar_graph_menu(tile=tile, x=x, y=y, measure_type=measure_type, df_name=df_name)
    elif graph_type == 'Table':
        number_of_columns = args_list[1]
        graph_menu = get_table_graph_menu(tile=tile, number_of_columns=number_of_columns)
    elif graph_type == 'Box Plot':
        axis_measure = args_list[0]
        graphed_variables = args_list[1]
        graph_orientation = args_list[2]
        show_data_points = args_list[3]
        graph_menu = get_box_plot_menu(tile=tile, axis_measure=axis_measure,
                                       graphed_variables=graphed_variables, graph_orientation=graph_orientation,
                                       df_name=df_name, show_data_points=show_data_points)
    else:
        raise PreventUpdate

    return graph_menu


@app.callback(
    [Output({'type': 'start-year-input', 'index': MATCH}, 'name'),
     Output({'type': 'start-year-input', 'index': MATCH}, 'value'),
     Output({'type': 'end-year-input', 'index': MATCH}, 'value'),
     Output({'type': 'start-secondary-input', 'index': MATCH}, 'value'),
     Output({'type': 'end-secondary-input', 'index': MATCH}, 'value')],
    [Input({'type': 'select-range-trigger', 'index': MATCH}, 'data-tile-tab'),
     Input({'type': 'select-range-trigger', 'index': MATCH}, 'data-dashboard-tab')],
    [State({'type': 'select-range-trigger', 'index': MATCH}, 'data-tile-start_year'),
     State({'type': 'select-range-trigger', 'index': MATCH}, 'data-tile-end_year'),
     State({'type': 'select-range-trigger', 'index': MATCH}, 'data-tile-start_secondary'),
     State({'type': 'select-range-trigger', 'index': MATCH}, 'data-tile-end_secondary'),
     State({'type': 'select-range-trigger', 'index': MATCH}, 'data-dashboard-start_year'),
     State({'type': 'select-range-trigger', 'index': MATCH}, 'data-dashboard-end_year'),
     State({'type': 'select-range-trigger', 'index': MATCH}, 'data-dashboard-start_secondary'),
     State({'type': 'select-range-trigger', 'index': MATCH}, 'data-dashboard-end_secondary')]
)
def load_select_range_inputs(tile_tab, dashboard_tab, tile_start_year, tile_end_year, tile_start_secondary,
                             tile_end_secondary, dashboard_start_year, dashboard_end_year, dashboard_start_secondary,
                             dashboard_end_secondary):

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    if changed_id == '.':
        raise PreventUpdate

    # if loading type is tile
    if 'data-tile-tab' in changed_id:
        date_tab = tile_tab
        start_year = tile_start_year
        end_year = tile_end_year
        start_secondary = tile_start_secondary
        end_secondary = tile_end_secondary

    # else, loading type is dashboard
    else:
        date_tab = dashboard_tab
        start_year = dashboard_start_year
        end_year = dashboard_end_year
        start_secondary = dashboard_start_secondary
        end_secondary = dashboard_end_secondary

    return date_tab, start_year, end_year, start_secondary, end_secondary


# load tile layout
@app.callback(
    [Output({'type': 'tile-title', 'index': MATCH}, 'value'),
     Output({'type': 'tile-customize-content', 'index': MATCH}, 'children'),
     Output({'type': 'data-menu-tile-loading', 'index': MATCH}, 'children'),
     Output({'type': 'reset-selected-layout', 'index': MATCH}, 'data-'),
     Output({'type': 'select-range-trigger', 'index': MATCH}, 'data-tile-tab'),
     Output({'type': 'select-range-trigger', 'index': MATCH}, 'data-tile-start_year'),
     Output({'type': 'select-range-trigger', 'index': MATCH}, 'data-tile-end_year'),
     Output({'type': 'select-range-trigger', 'index': MATCH}, 'data-tile-start_secondary'),
     Output({'type': 'select-range-trigger', 'index': MATCH}, 'data-tile-end_secondary')],
    [Input({'type': 'select-layout-dropdown', 'index': MATCH}, 'value')])
def _load_tile_layout(selected_layout):

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    if changed_id == '.' or selected_layout == '' or selected_layout is None:
        raise PreventUpdate

    changed_index = int(search(r'\d+', changed_id).group())

    df_name = saved_layouts[selected_layout]['Data Set']

    #  --------- create customize menu ---------

    graph_type = saved_layouts[selected_layout]['Graph Type']
    args_list = saved_layouts[selected_layout]['Args List']

    graph_menu = load_graph_menu(graph_type=graph_type, tile=changed_index, df_name=df_name, args_list=args_list)

    customize_content = get_customize_content(tile=changed_index, graph_type=graph_type, graph_menu=graph_menu)

    #  --------- create data sidemenu ---------

    # set hierarchy toggle value (level vs specific)
    hierarchy_toggle = saved_layouts[selected_layout]['Hierarchy Toggle']
    # set level value selection
    level_value = saved_layouts[selected_layout]['Level Value']
    # set specific item hierarchy button path
    hierarchy_button_path = saved_layouts[selected_layout]['State of Display']
    # set the value of "Graph All" checkbox
    graph_all_toggle = saved_layouts[selected_layout]['Graph All Toggle']
    # set gregorian/fiscal toggle value
    fiscal_toggle = saved_layouts[selected_layout]['Fiscal Toggle']
    # set timeframe radio buttons selection
    input_method = saved_layouts[selected_layout]['Timeframe']
    # set num periods
    num_periods = saved_layouts[selected_layout]['Num Periods']
    # set period type
    period_type = saved_layouts[selected_layout]['Period Type']

    data_content = get_data_menu(tile=changed_index, df_name=df_name, mode='tile-loading',
                                 hierarchy_toggle=hierarchy_toggle, level_value=level_value,
                                 hierarchy_button_path=hierarchy_button_path, graph_all_toggle=graph_all_toggle,
                                 fiscal_toggle=fiscal_toggle, input_method=input_method, num_periods=num_periods,
                                 period_type=period_type)

    # show and set 'Select Range' inputs if selected, else leave hidden and unset
    if saved_layouts[selected_layout]['Timeframe'] == 'select-range':
        tab = saved_layouts[selected_layout]['Date Tab']
        start_year = saved_layouts[selected_layout]['Start Year']
        end_year = saved_layouts[selected_layout]['End Year']
        start_secondary = saved_layouts[selected_layout]['Start Secondary']
        end_secondary = saved_layouts[selected_layout]['End Secondary']
    else:
        tab = start_year = end_year = start_secondary = end_secondary = no_update

    return selected_layout, customize_content, data_content, 1, tab, start_year, end_year, start_secondary, end_secondary


# resets selected layout dropdown value to ''
@app.callback(
    Output({'type': 'select-layout-dropdown', 'index': MATCH}, 'value'),
    [Input({'type': 'reset-selected-layout', 'index': MATCH}, 'data-')]
)
def _reset_selected_layout(trigger):

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    if changed_id == '.':
        raise PreventUpdate

    return ''


# load dashboard layout
@app.callback(
    # dashboard title
    [Output('dashboard-title', 'value'),
     # tile content
     Output('div-body-wrapper', 'children'),
     # data tile 0
     Output({'type': 'data-menu-dashboard-loading', 'index': 0}, 'children'),
     Output({'type': 'select-range-trigger', 'index': 0}, 'data-dashboard-tab'),
     Output({'type': 'select-range-trigger', 'index': 0}, 'data-dashboard-start_year'),
     Output({'type': 'select-range-trigger', 'index': 0}, 'data-dashboard-end_year'),
     Output({'type': 'select-range-trigger', 'index': 0}, 'data-dashboard-start_secondary'),
     Output({'type': 'select-range-trigger', 'index': 0}, 'data-dashboard-end_secondary'),
     # data tile 1
     Output({'type': 'data-menu-dashboard-loading', 'index': 1}, 'children'),
     Output({'type': 'select-range-trigger', 'index': 1}, 'data-dashboard-tab'),
     Output({'type': 'select-range-trigger', 'index': 1}, 'data-dashboard-start_year'),
     Output({'type': 'select-range-trigger', 'index': 1}, 'data-dashboard-end_year'),
     Output({'type': 'select-range-trigger', 'index': 1}, 'data-dashboard-start_secondary'),
     Output({'type': 'select-range-trigger', 'index': 1}, 'data-dashboard-end_secondary'),
     # data tile 2
     Output({'type': 'data-menu-dashboard-loading', 'index': 2}, 'children'),
     Output({'type': 'select-range-trigger', 'index': 2}, 'data-dashboard-tab'),
     Output({'type': 'select-range-trigger', 'index': 2}, 'data-dashboard-start_year'),
     Output({'type': 'select-range-trigger', 'index': 2}, 'data-dashboard-end_year'),
     Output({'type': 'select-range-trigger', 'index': 2}, 'data-dashboard-start_secondary'),
     Output({'type': 'select-range-trigger', 'index': 2}, 'data-dashboard-end_secondary'),
     # data tile 3
     Output({'type': 'data-menu-dashboard-loading', 'index': 3}, 'children'),
     Output({'type': 'select-range-trigger', 'index': 3}, 'data-dashboard-tab'),
     Output({'type': 'select-range-trigger', 'index': 3}, 'data-dashboard-start_year'),
     Output({'type': 'select-range-trigger', 'index': 3}, 'data-dashboard-end_year'),
     Output({'type': 'select-range-trigger', 'index': 3}, 'data-dashboard-start_secondary'),
     Output({'type': 'select-range-trigger', 'index': 3}, 'data-dashboard-end_secondary'),
     # data tile 4
     Output({'type': 'data-menu-dashboard-loading', 'index': 4}, 'children'),
     Output({'type': 'select-range-trigger', 'index': 4}, 'data-dashboard-tab'),
     Output({'type': 'select-range-trigger', 'index': 4}, 'data-dashboard-start_year'),
     Output({'type': 'select-range-trigger', 'index': 4}, 'data-dashboard-end_year'),
     Output({'type': 'select-range-trigger', 'index': 4}, 'data-dashboard-start_secondary'),
     Output({'type': 'select-range-trigger', 'index': 4}, 'data-dashboard-end_secondary'),
     # num tiles update
     Output('num-tiles-4', 'data-num-tiles')],
    [Input('select-dashboard-dropdown', 'value')]
)
def _load_dashboard_layout(selected_dashboard):

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    if changed_id == '.':
        raise PreventUpdate

    #  --------- create tile layout ---------

    tile_keys = []

    dms = [{'Content': no_update, 'Tab': no_update, 'Start Year': no_update, 'End Year': no_update,
            'Start Secondary': no_update, 'End Secondary': no_update},
           {'Content': no_update, 'Tab': no_update, 'Start Year': no_update, 'End Year': no_update,
            'Start Secondary': no_update, 'End Secondary': no_update},
           {'Content': no_update, 'Tab': no_update, 'Start Year': no_update, 'End Year': no_update,
            'Start Secondary': no_update, 'End Secondary': no_update},
           {'Content': no_update, 'Tab': no_update, 'Start Year': no_update, 'End Year': no_update,
            'Start Secondary': no_update, 'End Secondary': no_update},
           {'Content': no_update, 'Tab': no_update, 'Start Year': no_update, 'End Year': no_update,
            'Start Secondary': no_update, 'End Secondary': no_update}]

    num_tiles = 0

    for dict_key, dict_value in saved_dashboards[selected_dashboard].items():

        if 'Tile' in dict_key:

            num_tiles += 1

            tile = int(search(r'\d+', dict_key).group())

            tile_title = dict_value['Tile Title']
            graph_type = dict_value['Tile Content']['Graph Type']
            args_list = dict_value['Tile Content']['Args List']
            link_state = dict_value['Tile Content']['Link']\

            if dict_value['Tile Content']['Link'] == 'fa fa-unlink':

                df_name = dict_value['Data Content']['Data Set']
                hierarchy_toggle = dict_value['Data Content']['Hierarchy Toggle']
                level_value = dict_value['Data Content']['Level Value']
                hierarchy_button_path = dict_value['Data Content']['State of Display']
                graph_all_toggle = dict_value['Data Content']['Graph All Toggle']
                fiscal_toggle = dict_value['Data Content']['Fiscal Toggle']
                timeframe = dict_value['Data Content']['Timeframe']
                num_periods = dict_value['Data Content']['Num Periods']
                period_type = dict_value['Data Content']['Period Type']

                dms[tile]['Content'] = get_data_menu(
                    tile=tile, df_name=df_name, mode='dashboard-loading', hierarchy_toggle=hierarchy_toggle,
                    level_value=level_value, hierarchy_button_path=hierarchy_button_path,
                    graph_all_toggle=graph_all_toggle, fiscal_toggle=fiscal_toggle, input_method=timeframe,
                    num_periods=num_periods, period_type=period_type)

                if timeframe == 'select-range':
                    date_tab = dict_value['Data Content']['Date Tab']
                    start_year = dict_value['Data Content']['Start Year']
                    end_year = dict_value['Data Content']['End Year']
                    start_secondary = dict_value['Data Content']['Start Secondary']
                    end_secondary = dict_value['Data Content']['End Secondary']

                else:
                    start_year = end_year = start_secondary = end_secondary = no_update
                    date_tab = ''

                dms[tile]['Tab'] = date_tab
                dms[tile]['Start Year'] = start_year
                dms[tile]['End Year'] = end_year
                dms[tile]['Start Secondary'] = start_secondary
                dms[tile]['End Secondary'] = end_secondary

            else:

                df_name = saved_dashboards[selected_dashboard]['Master Data']['Data Set']
                if saved_dashboards[selected_dashboard]['Master Data']['Timeframe'] != 'select-range':
                    dms[tile]['Tab'] = ''

            graph_menu = load_graph_menu(graph_type=graph_type, tile=tile, df_name=df_name, args_list=args_list)

            customize_content = get_customize_content(tile=tile, graph_type=graph_type, graph_menu=graph_menu)

            tile_key = {'Tile Title': tile_title, 'Link': link_state, 'Customize Content': customize_content}
            tile_keys.append(tile_key)

        elif dict_key == 'Master Data':

            df_name = dict_value['Data Set']
            hierarchy_toggle = dict_value['Hierarchy Toggle']
            level_value = dict_value['Level Value']
            hierarchy_button_path = dict_value['State of Display']
            graph_all_toggle = dict_value['Graph All Toggle']
            fiscal_toggle = dict_value['Fiscal Toggle']
            timeframe = dict_value['Timeframe']
            num_periods = dict_value['Num Periods']
            period_type = dict_value['Period Type']

            dms[4]['Content'] = get_data_menu(
                tile=4, df_name=df_name, mode='dashboard-loading', hierarchy_toggle=hierarchy_toggle,
                level_value=level_value, hierarchy_button_path=hierarchy_button_path,
                graph_all_toggle=graph_all_toggle, fiscal_toggle=fiscal_toggle, input_method=timeframe,
                num_periods=num_periods, period_type=period_type)

            if timeframe == 'select-range':
                date_tab = dict_value['Date Tab']
                start_year = dict_value['Start Year']
                end_year = dict_value['End Year']
                start_secondary = dict_value['Start Secondary']
                end_secondary = dict_value['End Secondary']
            else:
                date_tab = start_year = end_year = start_secondary = end_secondary = no_update

            dms[4]['Tab'] = date_tab
            dms[4]['Start Year'] = start_year
            dms[4]['End Year'] = end_year
            dms[4]['Start Secondary'] = start_secondary
            dms[4]['End Secondary'] = end_secondary

    children = get_div_body(num_tiles=num_tiles, input_tiles=None, tile_keys=tile_keys)

    return (selected_dashboard,

            children,

            dms[0]['Content'],
            dms[0]['Tab'], dms[0]['Start Year'], dms[0]['End Year'], dms[0]['Start Secondary'], dms[0]['End Secondary'],

            dms[1]['Content'],
            dms[1]['Tab'], dms[1]['Start Year'], dms[1]['End Year'], dms[1]['Start Secondary'], dms[1]['End Secondary'],

            dms[2]['Content'],
            dms[2]['Tab'], dms[2]['Start Year'], dms[2]['End Year'], dms[2]['Start Secondary'], dms[2]['End Secondary'],

            dms[3]['Content'],
            dms[3]['Tab'], dms[3]['Start Year'], dms[3]['End Year'], dms[3]['Start Secondary'], dms[3]['End Secondary'],

            dms[4]['Content'],
            dms[4]['Tab'], dms[4]['Start Year'], dms[4]['End Year'], dms[4]['Start Secondary'], dms[4]['End Secondary'],

            num_tiles)


# resets selected dashboard dropdown value to ''
@app.callback(
    Output('select-dashboard-dropdown', 'value'),
    [Input({'type': 'select-range-trigger', 'index': ALL}, 'data-dashboard-tab')]
)
def _reset_selected_dashboard(trigger):

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    if changed_id == '.':
        raise PreventUpdate

    return ''
