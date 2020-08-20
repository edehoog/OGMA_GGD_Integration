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
    get_data_menu, get_customize_content
from apps.OPG001.app import app
from apps.OPG001.data import VIEW_CONTENT_HIDE, VIEW_CONTENT_SHOW, CUSTOMIZE_CONTENT_HIDE, CUSTOMIZE_CONTENT_SHOW, \
    DATA_CONTENT_HIDE, DATA_CONTENT_SHOW, get_label, LAYOUT_CONTENT_SHOW, \
    LAYOUT_CONTENT_HIDE, X_AXIS_OPTIONS, LOADED_DFS, BAR_X_AXIS_OPTIONS
from apps.OPG001.saving_functions import saved_layouts, delete_layout, save_layout_state, save_layout_to_file, \
    save_layout_to_db, saved_dashboards, save_dashboard_state, save_dashboard_to_file, delete_dashboard, \
    get_dashboard_attributes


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
     Input('num-tiles-3', 'data-num-tiles')]
)
def _update_num_tiles(input1, input2):
    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
    if 'num-tiles-2' in changed_id:
        result = input1
    else:
        result = input2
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
         Output({'type': 'update-graph-trigger', 'index': x}, 'data-')],
        [Input({'type': 'graph-menu-trigger', 'index': x}, 'data-'),
         Input({'type': 'graph-type-dropdown', 'index': x}, 'value'),
         Input({'type': 'tile-link', 'index': x}, 'className')],
        [State({'type': 'div-graph-options', 'index': x}, 'children'),
         State({'type': 'data-set', 'index': x}, 'value'),
         State({'type': 'data-set', 'index': 4}, 'value')]
    )
    def _update_graph_menu(df_trigger, selected_graph_type, link_state, graph_options_state, df_name, master_df_name):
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
            return no_update, 1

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

        return menu, update_graph_trigger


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
def _manage_data_sidemenus(closed_tile, links_style, selected_layout, data_clicks, data_close_clicks, df_name_0,
                           df_name_1, df_name_2, df_name_3, df_name_4, data_states, sidemenu_style_states):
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

    # if 'data-menu-close' requested, close all data menus
    if 'data-menu-close' in changed_id:
        pass

    # if 'tile-closed-trigger' requested
    elif 'tile-closed-trigger.data-' == changed_id:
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
         Output({'type': 'set-dropdown-options-trigger', 'index': y}, 'children'),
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

            # if tile is untitled, prevent updates but return save message
            if graph_title == '':
                save_message = get_label('Layouts require a title to be saved')
                update_options_trigger = no_update
                delete_dropdown_val = no_update

            # if a saved layout with the selected title already exists, prevent updates but return save message
            elif graph_title in saved_layouts:
                save_message = get_label('A saved layout already has this title')
                update_options_trigger = no_update
                delete_dropdown_val = no_update

            # else, title is valid to be saved
            else:
                elements_to_save = {'Graph Type': graph_type,
                                    'Args List': args_list,
                                    'Fiscal Toggle': fiscal_toggle,
                                    'Input Method': input_method,
                                    'Time period': x_time_period,
                                    'Period Type': period_type,
                                    'Hierarchy Toggle': hierarchy_toggle,
                                    'Hierarchy Level Value': hierarchy_level_dropdown,
                                    'Data Set': df_name,
                                    'Hierarchy Graph All Toggle': graph_children_toggle,
                                    'State Of Display': state_of_display}
                # if input method is 'select-range', add the states of the select range inputs
                if input_method == 'select-range':
                    elements_to_save['Selected Tab'] = tab
                    elements_to_save['Start Year'] = year_start
                    elements_to_save['End Year'] = year_end
                    elements_to_save['Secondary Start'] = secondary_start
                    elements_to_save['Secondary End'] = secondary_end

                # calls the save_graph_state function to save the graph to the sessions dictionary
                save_layout_state(graph_title, elements_to_save)
                # saves the graph title and layout to the file where you are storing all of the saved layouts
                save_layout_to_file(saved_layouts)
                # saves the graph layout to the database
                save_layout_to_db(graph_title)

                save_message = get_label('You have saved the layout')
                update_options_trigger = 'trigger'
                delete_dropdown_val = no_update

        # If a layout has been selected to delete and the confirm delete button has been pressed, delete the layout
        elif 'delete' in trigger and remove_layout != '':
            # calls the delete_layout function that removes the selected layout from the saved layouts file
            delete_layout(remove_layout, saved_layouts)

            save_message = ''
            update_options_trigger = 'trigger'
            delete_dropdown_val = ''

        # else, 'delete' in trigger while no layout to delete was selected, raise PreventUpdate, clear save message
        else:
            save_message = ''
            update_options_trigger = no_update
            delete_dropdown_val = no_update

        return save_message, update_options_trigger, delete_dropdown_val


@app.callback(
    [Output({'type': 'select-layout-dropdown', 'index': ALL}, 'options'),
     Output({'type': 'delete-layout-dropdown', 'index': ALL}, 'options')],
    [Input({'type': 'set-dropdown-options-trigger', 'index': ALL}, 'children')]
)
def _save_tile(options):
    return [[{'label': key, 'value': key} for key in saved_layouts]] * len(options), [
        [{'label': key, 'value': key} for key in saved_layouts]] * len(options)


# **********************************************DASHBOARD SAVING******************************************************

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
        Output('saved-dashboards-div', 'children'),
        Output('saved-dashboards', 'options')
    ],
    [  # save, the save button for the dashboard
        Input('button-save-dashboard', 'n_clicks'),
        # dashboard to delete
        Input('delete-dashboard', 'value'),
    ],
    [  # dashboard title
        State('dashboard-title', 'value'),
        # the inputs that make the unique layout, these will be different due to the different data and set up
        # tile title
        State({'type': 'tile-title', 'index': ALL}, 'value'),  # *deleted tile index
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
        # selected data set
        State({'type': 'data-set', 'index': 0}, 'value'),  # *added
        State({'type': 'data-set', 'index': 1}, 'value'),  # *added
        State({'type': 'data-set', 'index': 2}, 'value'),  # *added
        State({'type': 'data-set', 'index': 3}, 'value'),  # *added
        State({'type': 'data-set', 'index': 4}, 'value'),  # *added
        # year start
        State({'type': 'start-year-input', 'index': 0}, 'value'),
        State({'type': 'start-year-input', 'index': 1}, 'value'),
        State({'type': 'start-year-input', 'index': 2}, 'value'),
        State({'type': 'start-year-input', 'index': 3}, 'value'),
        State({'type': 'start-year-input', 'index': 4}, 'value'),
        # year end
        State({'type': 'end-year-input', 'index': 0}, 'value'),
        State({'type': 'end-year-input', 'index': 1}, 'value'),
        State({'type': 'end-year-input', 'index': 2}, 'value'),
        State({'type': 'end-year-input', 'index': 3}, 'value'),
        State({'type': 'end-year-input', 'index': 4}, 'value'),
        # hierarchy toggle
        State({'type': 'hierarchy-toggle', 'index': 0}, 'value'),
        State({'type': 'hierarchy-toggle', 'index': 1}, 'value'),
        State({'type': 'hierarchy-toggle', 'index': 2}, 'value'),
        State({'type': 'hierarchy-toggle', 'index': 3}, 'value'),
        State({'type': 'hierarchy-toggle', 'index': 4}, 'value'),
        # level filter
        State({'type': 'hierarchy_level_dropdown', 'index': 0}, 'value'),
        State({'type': 'hierarchy_level_dropdown', 'index': 1}, 'value'),
        State({'type': 'hierarchy_level_dropdown', 'index': 2}, 'value'),
        State({'type': 'hierarchy_level_dropdown', 'index': 3}, 'value'),
        State({'type': 'hierarchy_level_dropdown', 'index': 4}, 'value'),
        # specific dropdown
        State({'type': 'hierarchy_specific_dropdown', 'index': 0}, 'value'),
        State({'type': 'hierarchy_specific_dropdown', 'index': 1}, 'value'),
        State({'type': 'hierarchy_specific_dropdown', 'index': 2}, 'value'),
        State({'type': 'hierarchy_specific_dropdown', 'index': 3}, 'value'),
        State({'type': 'hierarchy_specific_dropdown', 'index': 4}, 'value'),
        # hierarchy display list
        State({'type': 'hierarchy_display_button', 'index': 0}, 'children'),
        State({'type': 'hierarchy_display_button', 'index': 1}, 'children'),
        State({'type': 'hierarchy_display_button', 'index': 2}, 'children'),
        State({'type': 'hierarchy_display_button', 'index': 3}, 'children'),
        State({'type': 'hierarchy_display_button', 'index': 4}, 'children'),
        # fiscal year toggle
        State({'type': 'fiscal-year-toggle', 'index': 0}, 'value'),
        State({'type': 'fiscal-year-toggle', 'index': 1}, 'value'),
        State({'type': 'fiscal-year-toggle', 'index': 2}, 'value'),
        State({'type': 'fiscal-year-toggle', 'index': 3}, 'value'),
        State({'type': 'fiscal-year-toggle', 'index': 4}, 'value'),
        # radio time frame
        State({'type': 'radio-timeframe', 'index': 0}, 'value'),
        State({'type': 'radio-timeframe', 'index': 1}, 'value'),
        State({'type': 'radio-timeframe', 'index': 2}, 'value'),
        State({'type': 'radio-timeframe', 'index': 3}, 'value'),
        State({'type': 'radio-timeframe', 'index': 4}, 'value'),
        # secondary input start (week, quarter, month)
        State({'type': 'start-secondary-input', 'index': 0}, 'value'),
        State({'type': 'start-secondary-input', 'index': 1}, 'value'),
        State({'type': 'start-secondary-input', 'index': 2}, 'value'),
        State({'type': 'start-secondary-input', 'index': 3}, 'value'),
        State({'type': 'start-secondary-input', 'index': 4}, 'value'),
        # secondary input end (week, quarter, month)
        State({'type': 'end-secondary-input', 'index': 0}, 'value'),
        State({'type': 'end-secondary-input', 'index': 1}, 'value'),
        State({'type': 'end-secondary-input', 'index': 2}, 'value'),
        State({'type': 'end-secondary-input', 'index': 3}, 'value'),
        State({'type': 'end-secondary-input', 'index': 4}, 'value'),
        # last x time period
        State({'type': 'num-periods', 'index': 0}, 'value'),
        State({'type': 'num-periods', 'index': 1}, 'value'),
        State({'type': 'num-periods', 'index': 2}, 'value'),
        State({'type': 'num-periods', 'index': 3}, 'value'),
        State({'type': 'num-periods', 'index': 4}, 'value'),
        # time period
        State({'type': 'period-type', 'index': 0}, 'value'),
        State({'type': 'period-type', 'index': 1}, 'value'),
        State({'type': 'period-type', 'index': 2}, 'value'),
        State({'type': 'period-type', 'index': 3}, 'value'),
        State({'type': 'period-type', 'index': 4}, 'value'),
        # tab
        State({'type': 'start-year-input', 'index': 0}, 'name'),
        State({'type': 'start-year-input', 'index': 1}, 'name'),
        State({'type': 'start-year-input', 'index': 2}, 'name'),
        State({'type': 'start-year-input', 'index': 3}, 'name'),
        State({'type': 'start-year-input', 'index': 4}, 'name'),
        # all tile data
        State({'type': 'tile', 'index': ALL}, 'children'),
    ]
)
def save_dashboard(save_clicks, remove_dashboard, dashboard_title, graph_title, link_state, graph_type,
                   args_list_0, args_list_1, args_list_2, args_list_3, data_set0, data_set1, data_set2, data_set3,
                   data_set4, year_start0, year_start1, year_start2, year_start3, year_start4, year_end0, year_end1,
                   year_end2, year_end3, year_end4, hierarchy_toggle0, hierarchy_toggle1, hierarchy_toggle2,
                   hierarchy_toggle3, hierarchy_toggle4, hierarchy_level_dropdown0, hierarchy_level_dropdown1,
                   hierarchy_level_dropdown2, hierarchy_level_dropdown3, hierarchy_level_dropdown4,
                   hierarchy_specific_dropdown0, hierarchy_specific_dropdown1, hierarchy_specific_dropdown2,
                   hierarchy_specific_dropdown3, hierarchy_specific_dropdown4, state_of_display0, state_of_display1,
                   state_of_display2, state_of_display3, state_of_display4, fiscal_toggle0, fiscal_toggle1,
                   fiscal_toggle2, fiscal_toggle3, fiscal_toggle4, input_method0, input_method1, input_method2,
                   input_method3, input_method4, secondary_start0, secondary_start1, secondary_start2, secondary_start3,
                   secondary_start4, secondary_end0, secondary_end1, secondary_end2, secondary_end3, secondary_end4,
                   x_time_period0, x_time_period1, x_time_period2, x_time_period3, x_time_period4, period_type0,
                   period_type1, period_type2, period_type3, period_type4, tab0, tab1, tab2, tab3, tab4, tile_data, ):
    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]
    elements_to_save = []

    if changed_id == '.':
        raise PreventUpdate

    year_start = [year_start0, year_start1, year_start2, year_start3, year_start4]
    year_end = [year_end0, year_end1, year_end2, year_end3, year_end4]
    hierarchy_toggle = [hierarchy_toggle0, hierarchy_toggle1, hierarchy_toggle2, hierarchy_toggle3, hierarchy_toggle4]
    hierarchy_level_dropdown = [hierarchy_level_dropdown0, hierarchy_level_dropdown1, hierarchy_level_dropdown2,
                                hierarchy_level_dropdown3, hierarchy_level_dropdown4]
    hierarchy_specific_dropdown = [hierarchy_specific_dropdown0, hierarchy_specific_dropdown1,
                                   hierarchy_specific_dropdown2, hierarchy_specific_dropdown3,
                                   hierarchy_specific_dropdown4]
    fiscal_toggle = [fiscal_toggle0, fiscal_toggle1, fiscal_toggle2, fiscal_toggle3, fiscal_toggle4]
    input_method = [input_method0, input_method1, input_method2, input_method3, input_method4]
    secondary_start = [secondary_start0, secondary_start1, secondary_start2, secondary_start3, secondary_start4]
    secondary_end = [secondary_end0, secondary_end1, secondary_end2, secondary_end3, secondary_end4]
    x_time_period = [x_time_period0, x_time_period1, x_time_period2, x_time_period3, x_time_period4]
    period_type = [period_type0, period_type1, period_type2, period_type3, period_type4]
    tab = [tab0, tab1, tab2, tab3, tab4]
    data_set = [data_set0, data_set1, data_set2, data_set3, data_set4]
    state_of_display = [state_of_display0, state_of_display1, state_of_display2, state_of_display3, state_of_display4]

    if type(state_of_display) == dict:
        state_of_display = [state_of_display]

    save_message = no_update
    deletable_dashboards_dropdown = no_update
    dashboard_title_output = no_update
    saved_dashboards_dropdown = no_update

    able_to_save = True
    if 'button-save-dashboard' in changed_id:
        if dashboard_title == '':
            save_message = get_label('Please enter a dashboard title.')
        else:
            for num in range(0, len(graph_title)):  # *changed
                if graph_title[num] == '':
                    tiles_missing_title = []
                    for x in range(num, len(graph_title)):
                        if graph_title[x] == '':
                            tiles_missing_title.append(x)
                    message = get_label('The following tiles have no title:')
                    for element in tiles_missing_title:
                        message = message + ' ' + str(element + 1)
                        if element != tiles_missing_title[-1]:
                            message = message + ','
                    tiles_missing_title.clear()
                    elements_to_save.clear()
                    able_to_save = False
                    save_message = message
                    break
                graph_title_save = graph_title[num]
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
                data_set_save = data_set[num]
                if num == 0:
                    args_list = args_list_0_save
                elif num == 1:
                    args_list = args_list_1_save
                elif num == 2:
                    args_list = args_list_2_save
                else:
                    args_list = args_list_3_save

                if link_state_save == 'fa fa-link':
                    year_start_save = year_start4
                    year_end_save = year_end4
                    hierarchy_toggle_save = hierarchy_toggle4
                    hierarchy_level_dropdown_save = hierarchy_level_dropdown4
                    hierarchy_specific_dropdown_save = hierarchy_specific_dropdown4
                    state_of_display_save = state_of_display4
                    fiscal_toggle_save = fiscal_toggle4
                    input_method_save = input_method4
                    secondary_start_save = secondary_start4
                    secondary_end_save = secondary_end4
                    x_time_period_save = x_time_period4
                    period_type_save = period_type4
                    tab_save = tab4
                    data_set_save = data_set4

                if hierarchy_toggle != 'Level Filter':  # potential issue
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
                                             'Graph Title:': graph_title_save,  # TODO: potential typo
                                             'Link State': 'fa fa-unlink',  # *modified
                                             'Data Set': data_set_save})  # *added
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
                                             'Hierarchy Specific Value': hierarchy_specific_dropdown_save,
                                             'State Of Display': state_of_display_save,
                                             'Graph Title:': graph_title_save,
                                             'Link State': 'fa fa-unlink',  # *modified
                                             'Data Set': data_set_save})  # *added
            if len(elements_to_save) >= 1 and able_to_save:
                elements_to_save = get_dashboard_attributes(elements_to_save, tile_data)  # None shoud be tile_data
                # calls the save_graph_state function to save the graph to the sessions dictionary
                save_dashboard_state(dashboard_title, elements_to_save)
                # saves the graph title and layout to the file where you are storing all of the saved layouts
                save_dashboard_to_file(saved_dashboards)
                save_message = get_label('You have saved the dashboard')
                # Outputs a new input element with no value
                dashboard_title_output = dashboard_title
                saved_dashboards_dropdown = [
                    dcc.Dropdown(id='saved-dashboards',
                                 options=[{
                                     'label': key, 'value': key} for key in saved_dashboards
                                 ],
                                 clearable=False,
                                 style={'width': '250px', 'font-size': '13px', 'box-sizing': 'border-box',
                                        'height': '35px'},
                                 value='',
                                 placeholder='Select a saved dashboard',  # TODO: need to add a label
                                 )
                ]
    elif 'delete-dashboard' in changed_id:
        if remove_dashboard != '':
            # calls the delete_layout function that removes the selected layout from the saved layouts file
            delete_dashboard(remove_dashboard, saved_dashboards)
            deletable_dashboards_dropdown = [
                dcc.Dropdown(id='delete-dashboard',
                             options=[{
                                 'label': key, 'value': key} for key in saved_dashboards
                             ],
                             style={'width': '300px', 'font-size': '13px'},
                             placeholder=get_label('Delete a dashboard layout...'),
                             value='')
            ]
        save_message = ''
        if remove_dashboard == dashboard_title:
            dashboard_title_output = ''
    delete_options = [{
        'label': key, 'value': key} for key in saved_dashboards
    ]

    saved_options = [{
        'label': key, 'value': key} for key in saved_dashboards
    ]

    return save_message, delete_options, deletable_dashboards_dropdown, dashboard_title_output, \
           saved_dashboards_dropdown, saved_options


# **************************************************LOADING********************************************************

def load_graph_menu(graph_type, selected_layout, tile, df_name):
    if graph_type == 'Line' or graph_type == 'Scatter' or graph_type == 'Bar':
        x = str(saved_layouts[selected_layout]['Args List'][0])
        measure_type = str(saved_layouts[selected_layout]['Args List'][1])
        y = saved_layouts[selected_layout]['Args List'][2]
        if graph_type == 'Line':
            graph_menu = get_line_graph_menu(tile=tile, x=x, y=y, measure_type=measure_type, df_name=df_name)
        elif graph_type == 'Scatter':
            graph_menu = get_scatter_graph_menu(tile=tile, x=x, y=y, measure_type=measure_type, df_name=df_name)
        else:
            graph_menu = get_bar_graph_menu(tile=tile, x=x, y=y, measure_type=measure_type, df_name=df_name)
    elif graph_type == 'Table':
        number_of_columns = int(saved_layouts[selected_layout]['Args List'][1])
        graph_menu = get_table_graph_menu(tile=tile, number_of_columns=number_of_columns)
    elif graph_type == 'Box Plot':
        axis_measure = str(saved_layouts[selected_layout]['Args List'][0])
        graphed_variables = saved_layouts[selected_layout]['Args List'][1]
        graph_orientation = str(saved_layouts[selected_layout]['Args List'][2])
        show_data_points = saved_layouts[selected_layout]['Args List'][3]
        graph_menu = get_box_plot_menu(tile=tile, axis_measure=axis_measure,
                                       graphed_variables=graphed_variables, graph_orientation=graph_orientation,
                                       df_name=df_name, show_data_points=show_data_points)
    else:
        raise PreventUpdate

    return graph_menu


def load_data_menu(save_location, selected_layout, tile, df_name, mode):
    # set hierarchy toggle value (level vs specific)
    hierarchy_toggle = save_location[selected_layout]['Hierarchy Toggle']
    # set level value selection
    level_value = save_location[selected_layout]['Hierarchy Level Value']
    # set specific item hierarchy button path
    hierarchy_button_path = save_location[selected_layout]['State Of Display']
    # set the value of "Graph All" checkbox
    graph_all_toggle = save_location[selected_layout]['Hierarchy Graph All Toggle']
    # set gregorian/fiscal toggle value
    fiscal_toggle = save_location[selected_layout]['Fiscal Toggle']
    # set timeframe radio buttons selection
    input_method = save_location[selected_layout]['Input Method']
    # set num periods
    num_periods = save_location[selected_layout]['Time period']
    # set period type
    period_type = save_location[selected_layout]['Period Type']

    return get_data_menu(tile=tile, df_name=df_name, mode=mode, hierarchy_toggle=hierarchy_toggle,
                         level_value=level_value, hierarchy_button_path=hierarchy_button_path,
                         graph_all_toggle=graph_all_toggle, fiscal_toggle=fiscal_toggle,
                         input_method=input_method, num_periods=num_periods, period_type=period_type)


# load tile layout
@app.callback(
    [Output({'type': 'tile-title', 'index': MATCH}, 'value'),
     Output({'type': 'tile-customize-content', 'index': MATCH}, 'children'),
     Output({'type': 'data-tile-inner', 'index': MATCH}, 'children'),
     Output({'type': 'reset-selected-layout', 'index': MATCH}, 'data-'),
     Output({'type': 'start-year-input', 'index': MATCH}, 'name'),
     Output({'type': 'start-year-input', 'index': MATCH}, 'value'),
     Output({'type': 'end-year-input', 'index': MATCH}, 'value'),
     Output({'type': 'start-secondary-input', 'index': MATCH}, 'value'),
     Output({'type': 'end-secondary-input', 'index': MATCH}, 'value')],
    [Input({'type': 'select-layout-dropdown', 'index': MATCH}, 'value')])
def _load_tile_layout(selected_layout):

    changed_id = [p['prop_id'] for p in dash.callback_context.triggered][0]

    if changed_id == '.' or selected_layout == '' or selected_layout is None:
        raise PreventUpdate

    changed_index = int(search(r'\d+', changed_id).group())

    df_name = saved_layouts[selected_layout]['Data Set']

    #  --------- create customize menu ---------

    graph_type = saved_layouts[selected_layout]['Graph Type']

    graph_menu = load_graph_menu(graph_type=graph_type, selected_layout=selected_layout, tile=changed_index,
                                 df_name=df_name)

    customize_content = get_customize_content(tile=changed_index, graph_type=graph_type, graph_menu=graph_menu)

    #  --------- create data sidemenu ---------

    data_content = load_data_menu(save_location=saved_layouts, selected_layout=selected_layout, tile=changed_index,
                                  df_name=df_name, mode='tile-loading')

    # show and set 'Select Range' inputs if selected, else leave hidden and unset
    if saved_layouts[selected_layout]['Input Method'] == 'select-range':
        tab = saved_layouts[selected_layout]['Selected Tab']
        start_year = saved_layouts[selected_layout]['Start Year']
        end_year = saved_layouts[selected_layout]['End Year']
        start_secondary = saved_layouts[selected_layout]['Secondary Start']
        end_secondary = saved_layouts[selected_layout]['Secondary End']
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
    # tile content
    [Output('div-body-inner', 'children'),
     # data tile 0
     Output({'type': 'data-tile-inner-dashboard', 'index': 0}, 'children'),
     Output({'type': 'start-year-input', 'index': 0}, 'name'),
     Output({'type': 'start-year-input', 'index': 0}, 'value'),
     Output({'type': 'end-year-input', 'index': 0}, 'value'),
     Output({'type': 'start-secondary-input', 'index': 0}, 'value'),
     Output({'type': 'end-secondary-input', 'index': 0}, 'value'),
     # data tile 1
     Output({'type': 'data-tile-inner-dashboard', 'index': 1}, 'children'),
     Output({'type': 'start-year-input', 'index': 1}, 'name'),
     Output({'type': 'start-year-input', 'index': 1}, 'value'),
     Output({'type': 'end-year-input', 'index': 1}, 'value'),
     Output({'type': 'start-secondary-input', 'index': 1}, 'value'),
     Output({'type': 'end-secondary-input', 'index': 1}, 'value'),
     # data tile 2
     Output({'type': 'data-tile-inner-dashboard', 'index': 2}, 'children'),
     Output({'type': 'start-year-input', 'index': 2}, 'name'),
     Output({'type': 'start-year-input', 'index': 2}, 'value'),
     Output({'type': 'end-year-input', 'index': 2}, 'value'),
     Output({'type': 'start-secondary-input', 'index': 2}, 'value'),
     Output({'type': 'end-secondary-input', 'index': 2}, 'value'),
     # data tile 3
     Output({'type': 'data-tile-inner-dashboard', 'index': 3}, 'children'),
     Output({'type': 'start-year-input', 'index': 3}, 'name'),
     Output({'type': 'start-year-input', 'index': 3}, 'value'),
     Output({'type': 'end-year-input', 'index': 3}, 'value'),
     Output({'type': 'start-secondary-input', 'index': 3}, 'value'),
     Output({'type': 'end-secondary-input', 'index': 3}, 'value'),
     # data tile 4
     Output({'type': 'data-tile-inner-dashboard', 'index': 4}, 'children'),
     Output({'type': 'start-year-input', 'index': 4}, 'name'),
     Output({'type': 'start-year-input', 'index': 4}, 'value'),
     Output({'type': 'end-year-input', 'index': 4}, 'value'),
     Output({'type': 'start-secondary-input', 'index': 4}, 'value'),
     Output({'type': 'end-secondary-input', 'index': 4}, 'value'),
     # num tiles update
     Output('num-tiles-4', 'data-num-tiles')],
    [Input('selected-dashboard', 'value')]
)
def _load_dashboard_layout(selected_dashboard):

    if [p['prop_id'] for p in dash.callback_context.triggered][0] == '.':
        raise PreventUpdate

    #  --------- create tile layout ---------

    tile_keys = []
    for i in range(len(saved_dashboards[selected_dashboard])):
        tile_title =
        link_state =
        graph_type =
        graph_menu = load_graph_menu(graph_type=graph_type, selected_layout=selected_layout, tile=tile, df_name=df_name)
        tile_key = [tile_title, link_state, graph_type, graph_menu]
        tile_keys.append(tile_key)

    children = get_tile_layout(num_tiles=num_tiles, input_tiles=None, mode='dashboard-loading', tile_keys=tile_keys)

    #  --------- create data menus ---------

    dms = {}

    for i in range(5):
        dms['DM ' + str(i)] = {}
        dms['DM ' + str(i)]['Content'] = load_data_menu(save_location=saved_dashboards, tile=i, df_name=df_name,
                                                        selected_layout=selected_layout, mode='dashboard-load')
        dms['DM ' + str(i)]['Tab'] =
        dms['DM ' + str(i)]['Start Year'] =
        dms['DM ' + str(i)]['End Year'] =
        dms['DM ' + str(i)]['Start Secondary'] =
        dms['DM ' + str(i)]['End Secondary'] =

    return (children,

            dms['DM 0']['Content'], dms['DM 0']['Tab'], dms['DM 0']['Start Year'], dms['DM 0']['End Year'],
            dms['DM 0']['Start Secondary'], dms['DM 0']['End Secondary'],

            dms['DM 1']['Content'], dms['DM 1']['Tab'], dms['DM 1']['Start Year'], dms['DM 1']['End Year'],
            dms['DM 1']['Start Secondary'], dms['DM 1']['End Secondary'],

            dms['DM 2']['Content'], dms['DM 2']['Tab'], dms['DM 2']['Start Year'], dms['DM 2']['End Year'],
            dms['DM 2']['Start Secondary'], dms['DM 2']['End Secondary'],

            dms['DM 3']['Content'], dms['DM 3']['Tab'], dms['DM 3']['Start Year'], dms['DM 3']['End Year'],
            dms['DM 3']['Start Secondary'], dms['DM 3']['End Secondary'],

            dms['DM 4']['Content'], dms['DM 4']['Tab'], dms['DM 4']['Start Year'], dms['DM 4']['End Year'],
            dms['DM 4']['Start Secondary'], dms['DM 4']['End Secondary'],

            num_tiles)

