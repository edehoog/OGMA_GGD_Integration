######################################################################################################################
"""
graphs.py

contains functions to generate graphs
"""
######################################################################################################################

# External Packages
from _datetime import datetime

import plotly.express as px
import dash_core_components as dcc
import dash_table
import dash_html_components as html
import dash
import pandas as pd
from re import search

# Internal Modules
from apps.OPG001.data import get_label, data_filter, LANGUAGE, customize_menu_filter, LOADED_DFS


# ***********************************************HELPER FUNCTIONS****************************************************

# create hover data
def make_hover_template(text_keys, data_list):
    hover_template = ''
    for i in range(len(text_keys)):
        hover_template = hover_template + '{}: %{{{}}}<br>'.format(get_label(text_keys[i]), data_list[i])
    return hover_template


# mark partial periods on graph
def set_partial_periods(fig, dataframe, graph_type):
    # Annotate partial data points
    partial_data_points = dataframe[dataframe['Partial Period']]
    index_vals = list(partial_data_points.index.values)
    partial_pos = {}  # Key: x_val, Value: list of y_vals
    for i in range(len(partial_data_points)):
        # Co-ordinates of marker to be labeled
        x_val = partial_data_points.loc[index_vals[i], 'Date of Event']
        y_val = partial_data_points.loc[index_vals[i], 'Measure Value']
        if x_val in partial_pos:
            # Add y_val to list associated with x_val
            current_y_list = partial_pos[x_val]
            current_y_list.append(y_val)
            partial_pos[x_val] = current_y_list
        else:
            # Create new list of y_vals
            partial_pos[x_val] = [y_val]
        partial_pos[x_val].sort(reverse=True)
    # None on bar graph due to formatting
    if graph_type != 'Bar':
        for i in partial_pos:
            for j in range(len(partial_pos[i])):
                if j == 0:
                    # Data point with highest y val (for each x) is labeled
                    fig.add_annotation(
                        x=i,
                        y=partial_pos[i][j],
                        text=get_label("Partial Period"),
                        showarrow=True,
                        arrowhead=7,
                        ax=0,
                        ay=-40,
                        bgcolor='#ffffff')
                else:
                    # Unlabeled black dots on lower data points
                    fig.add_annotation(
                        x=i,
                        y=partial_pos[i][j],
                        text="",
                        arrowhead=7,
                        ax=0,
                        ay=0)
    return fig


# line graph layout
def get_line_figure(arg_value, dff, hierarchy_specific_dropdown, hierarchy_level_dropdown, hierarchy_path,
                    hierarchy_type, hierarchy_graph_children, tile_title, df_name):
    # arg_value[0] = xaxis selector
    # arg_value[1] = measure type selector
    # arg_value[2] = variable names selector

    if hierarchy_type == 'Level Filter' or (hierarchy_type == 'Specific Item' and
                                            hierarchy_graph_children == ['graph_children']):
        return get_line_figure_multi(arg_value, dff, hierarchy_level_dropdown, hierarchy_path, hierarchy_type,
                                     tile_title, df_name)
    else:
        return get_line_figure_specific(arg_value, dff, hierarchy_specific_dropdown, hierarchy_path, tile_title)


def get_line_figure_specific(arg_value, dff, hierarchy_specific_dropdown, hierarchy_path, tile_title):
    # arg_value[0] = xaxis selector
    # arg_value[1] = measure type selector
    # arg_value[2] = variable names selector

    # Specialty filtering
    filtered_df = customize_menu_filter(dff, arg_value[1], arg_value[2])

    if not filtered_df.empty:
        # Title setup
        if tile_title:
            title = tile_title
        else:
            # Generate title if there is no user entered title
            title = '{}: {} vs {}'.format(hierarchy_specific_dropdown, arg_value[1],
                                          get_label('Time')) if hierarchy_specific_dropdown else '{}: {} vs {}'.format(
                hierarchy_path[-1], arg_value[1], get_label('Time'))
        title += '<br><sub>Data Accessed on {} </sub>'.format(datetime.date(datetime.now()))

        fig = px.line(
            title=title,
            data_frame=filtered_df,
            x='Date of Event',
            y='Measure Value',
            color='Variable Name')
        fig.update_layout(
            xaxis={'title': get_label('Time')},
            yaxis={'title': arg_value[1]},
            legend_title_text=get_label('Variable Names'),
            overwrite=True,
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)'
        )
        fig = set_partial_periods(fig, filtered_df, 'Line')
        filtered_df['Partial Period'] = filtered_df['Partial Period'].transform(
            lambda j: get_label('TRUE') if j else get_label('FALSE'))

        # Set custom hover text
        text_keys = ['Date', 'Measure Value', 'Partial Period']
        data_list = ['x', 'y', 'customdata']
        fig.update_traces(
            customdata=filtered_df['Partial Period'],
            hovertemplate=make_hover_template(text_keys, data_list)
        )
    else:
        # Empty graph
        fig = px.line().update_layout(
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
    graph = dcc.Graph(
        id='graph-display',
        className='fill-container',
        responsive=True,
        config=dict(locale=LANGUAGE),
        figure=fig)
    return graph


def get_line_figure_multi(arg_value, dff, hierarchy_level_dropdown, hierarchy_path, hierarchy_type, tile_title,
                          df_name):
    # arg_value[0] = xaxis selector
    # arg_value[1] = measure type selector
    # arg_value[2] = variable names selector

    # Specialty filtering
    filtered_df = customize_menu_filter(dff, arg_value[1], arg_value[2])

    if not filtered_df.empty:
        # Title setup
        if tile_title:
            title = tile_title
        else:
            # Generate title if there is no user entered title
            if hierarchy_type == 'Level Filter':
                # Whole level graph title
                title = '{}: {} vs {}'.format(get_label(hierarchy_level_dropdown), arg_value[1], get_label('Time'))
            elif len(hierarchy_path) != 0:
                # Item's children graph title
                if LANGUAGE == 'en':
                    title = '{}\'s {}'.format(hierarchy_path[-1], get_label('Children'))
                else:
                    title = '{} {}'.format(get_label('Children of'), hierarchy_path[-1])
                title = title + ': {} vs {}'.format(arg_value[1], get_label('Time'))
            else:
                # Root's children graph title
                title = '{}: {} vs {}'.format(get_label("Root's Children"), arg_value[1], get_label('Time'))
        title += '<br><sub>Data Accessed on {} </sub>'.format(datetime.date(datetime.now()))

        fig = px.line(
            title=title,
            data_frame=filtered_df,
            x='Date of Event',
            y='Measure Value',
            color=filtered_df[hierarchy_level_dropdown] if hierarchy_type == 'Level Filter' else
            filtered_df[LOADED_DFS[df_name].HIERARCHY_LEVELS[len(hierarchy_path)]],
            line_group='Variable Name',
            hover_name='Variable Name')
        fig.update_layout(
            xaxis={'title': get_label('Time')},
            yaxis={'title': arg_value[1]},
            legend_title_text=get_label(hierarchy_level_dropdown) if hierarchy_type == 'Level Filter' else
            get_label(LOADED_DFS[df_name].HIERARCHY_LEVELS[len(hierarchy_path)]),
            overwrite=True,
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
        fig = set_partial_periods(fig, filtered_df, 'Line')
        filtered_df['Partial Period'] = filtered_df['Partial Period'].transform(
            lambda j: get_label('TRUE') if j else get_label('FALSE'))

        # Set custom hover text
        text_keys = ['Date', 'Measure Value', 'Partial Period']
        data_list = ['x', 'y', 'customdata']
        fig.update_traces(
            customdata=filtered_df['Partial Period'],
            hovertemplate=make_hover_template(text_keys, data_list)
        )
    else:
        # if hierarchy toggle set to "Level Filter"
        if hierarchy_type == 'Level Filter':
            # if df empty because no hierarchy level selected, leave titles blank
            if not hierarchy_level_dropdown:
                title = "" if not tile_title else tile_title
                sub_title = "" if not tile_title else "No Data Specified"
            # else, hierarchy level selected but df empty because no data was found
            else:
                title = '{}: {} {}'.format(get_label(hierarchy_level_dropdown), arg_value[0],
                                           get_label('Distribution')) if not tile_title else tile_title
                sub_title = "No Data Found"
        # else, hierarchy toggle set to "Specific Item" with "Graph All in Dropdown" selected
        else:
            # if tile has been manually set, use as title
            if tile_title:
                title = tile_title
            # a specific selection has been made
            elif len(hierarchy_path) != 0:
                # Specific item's children graph title
                if LANGUAGE == 'en':
                    title = '{}\'s {}'.format(hierarchy_path[-1], get_label('Children'))
                else:
                    title = '{} {}'.format(get_label('Children of'), hierarchy_path[-1])
                title = title + ': {} {}'.format(arg_value[0], get_label('Distribution'))
            else:
                # Roots children graph title
                title = '{}: {} {}'.format(get_label("Root's Children"), arg_value[0], get_label('Distribution'))
            sub_title = "No Data Found"

        title += '<br><sub>{} </sub>'.format(sub_title)

        fig = px.line(
            title=title if sub_title != "" else None)
        fig.update_layout(
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
    graph = dcc.Graph(
        id='graph-display',
        className='fill-container',
        responsive=True,
        config=dict(locale=LANGUAGE),
        figure=fig)
    return graph


# scatter graph layout
def get_scatter_figure(arg_value, dff, hierarchy_specific_dropdown, hierarchy_level_dropdown, hierarchy_path,
                       hierarchy_type, hierarchy_graph_children, tile_title, df_name):
    # arg_value[0] = xaxis selector
    # arg_value[1] = measure type selector
    # arg_value[2] = variable names selector
    if hierarchy_type == 'Level Filter' or (hierarchy_type == 'Specific Item' and
                                            hierarchy_graph_children == ['graph_children']):
        return get_scatter_figure_multi(arg_value, dff, hierarchy_level_dropdown, hierarchy_path, hierarchy_type,
                                        tile_title, df_name)
    else:
        return get_scatter_figure_specific(arg_value, dff, hierarchy_specific_dropdown, hierarchy_path, tile_title)


def get_scatter_figure_specific(arg_value, dff, hierarchy_specific_dropdown, hierarchy_path, tile_title):
    # arg_value[0] = xaxis selector
    # arg_value[1] = measure type selector
    # arg_value[2] = variable names selector

    # Specialty filtering
    filtered_df = customize_menu_filter(dff, arg_value[1], arg_value[2])

    if not filtered_df.empty:
        # Title setup
        if tile_title:
            title = tile_title
        else:
            title = '{}: {} vs {}'.format(hierarchy_specific_dropdown, arg_value[1],
                                          get_label('Time')) if hierarchy_specific_dropdown else '{}: {} vs {}'.format(
                hierarchy_path[-1], arg_value[1], get_label('Time'))
        title += '<br><sub>Data Accessed on {} </sub>'.format(datetime.date(datetime.now()))

        fig = px.scatter(
            title=title,
            data_frame=filtered_df,
            x='Date of Event',
            y='Measure Value',
            color='Variable Name')
        fig.update_layout(
            xaxis={'title': get_label('Time')},
            yaxis={'title': arg_value[1]},
            legend_title_text=get_label('Variable Names'),
            overwrite=True,
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)'
        )
        fig = set_partial_periods(fig, filtered_df, 'Scatter')
        filtered_df['Partial Period'] = filtered_df['Partial Period'].transform(
            lambda j: get_label('TRUE') if j else get_label('FALSE'))

        # Set custom hover text
        text_keys = ['Date', 'Measure Value', 'Partial Period']
        data_list = ['x', 'y', 'customdata']
        fig.update_traces(
            customdata=filtered_df['Partial Period'],
            hovertemplate=make_hover_template(text_keys, data_list)
        )
    else:
        # Empty graph
        fig = px.line().update_layout(
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
    graph = dcc.Graph(
        id='graph-display',
        className='fill-container',
        responsive=True,
        config=dict(locale=LANGUAGE),
        figure=fig)
    return graph


def get_scatter_figure_multi(arg_value, dff, hierarchy_level_dropdown, hierarchy_path, hierarchy_type, tile_title,
                             df_name):
    # arg_value[0] = xaxis selector
    # arg_value[1] = measure type selector
    # arg_value[2] = variable names selector

    # Specialty filtering
    filtered_df = customize_menu_filter(dff, arg_value[1], arg_value[2])

    if not filtered_df.empty:
        # Title setup
        if tile_title:
            title = tile_title
        else:
            # Generate title if there is no user entered title
            if hierarchy_type == 'Level Filter':
                # Whole level graph title
                title = '{}: {} vs {}'.format(get_label(hierarchy_level_dropdown), arg_value[1], get_label('Time'))
            elif len(hierarchy_path) != 0:
                # Specific item's children graph title
                if LANGUAGE == 'en':
                    title = '{}\'s {}'.format(hierarchy_path[-1], get_label('Children'))
                else:
                    title = '{} {}'.format(get_label('Children of'), hierarchy_path[-1])
                title = title + ': {} vs {}'.format(arg_value[1], get_label('Time'))
            else:
                # Root's children graph title
                title = '{}\'s {}: {} vs {}'.format(get_label('Root'), get_label('Children'), arg_value[1],
                                                    get_label('Time'))
        title += '<br><sub>Data Accessed on {} </sub>'.format(datetime.date(datetime.now()))

        fig = px.scatter(
            title=title,
            data_frame=filtered_df,
            x='Date of Event',
            y='Measure Value',
            color=filtered_df[hierarchy_level_dropdown] if hierarchy_type == 'Level Filter' else
            filtered_df[LOADED_DFS[df_name].HIERARCHY_LEVELS[len(hierarchy_path)]],
            hover_name='Variable Name')
        fig.update_layout(
            xaxis={'title': get_label('Time')},
            yaxis={'title': arg_value[1]},
            legend_title_text=get_label(hierarchy_level_dropdown) if hierarchy_type == 'Level Filter' else
            get_label(LOADED_DFS[df_name].HIERARCHY_LEVELS[len(hierarchy_path)]),
            overwrite=True,
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)'
        )
        fig = set_partial_periods(fig, filtered_df, 'Scatter')
        filtered_df['Partial Period'] = filtered_df['Partial Period'].transform(
            lambda j: get_label('TRUE') if j else get_label('FALSE'))

        # Setup custom hover text
        text_keys = ['Date', 'Measure Value', 'Partial Period']
        data_list = ['x', 'y', 'customdata']
        fig.update_traces(
            customdata=filtered_df['Partial Period'],
            hovertemplate=make_hover_template(text_keys, data_list)
        )
    else:
        # if hierarchy toggle set to "Level Filter"
        if hierarchy_type == 'Level Filter':
            # if df empty because no hierarchy level selected, leave titles blank
            if not hierarchy_level_dropdown:
                title = "" if not tile_title else tile_title
                sub_title = "" if not tile_title else "No Data Specified"
            # else, hierarchy level selected but df empty because no data was found
            else:
                title = '{}: {} {}'.format(get_label(hierarchy_level_dropdown), arg_value[0],
                                           get_label('Distribution')) if not tile_title else tile_title
                sub_title = "No Data Found"
        # else, hierarchy toggle set to "Specific Item" with "Graph All in Dropdown" selected
        else:
            # if tile has been manually set, use as title
            if tile_title:
                title = tile_title
            # a specific selection has been made
            elif len(hierarchy_path) != 0:
                # Specific item's children graph title
                if LANGUAGE == 'en':
                    title = '{}\'s {}'.format(hierarchy_path[-1], get_label('Children'))
                else:
                    title = '{} {}'.format(get_label('Children of'), hierarchy_path[-1])
                title = title + ': {} {}'.format(arg_value[0], get_label('Distribution'))
            else:
                # Roots children graph title
                title = '{}: {} {}'.format(get_label("Root's Children"), arg_value[0], get_label('Distribution'))
            sub_title = "No Data Found"

        title += '<br><sub>{} </sub>'.format(sub_title)

        fig = px.line(
            title=title if sub_title != "" else None)
        fig.update_layout(
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
    graph = dcc.Graph(
        id='graph-display',
        className='fill-container',
        responsive=True,
        config=dict(locale=LANGUAGE),
        figure=fig)
    return graph


# bar graph layout
def get_bar_figure(arg_value, dff, hierarchy_specific_dropdown, hierarchy_level_dropdown, hierarchy_path,
                   hierarchy_type, hierarchy_graph_children, tile_title, df_name):
    # arg_value[0] = group by (x axis)
    # arg_value[1] = measure type selector
    # arg_value[2] = variable names selector
    if hierarchy_type == 'Level Filter' or (hierarchy_type == 'Specific Item' and
                                            hierarchy_graph_children == ['graph_children']):
        return get_bar_figure_multi(arg_value, dff, hierarchy_level_dropdown, hierarchy_path, hierarchy_type,
                                    tile_title, df_name)
    else:
        return get_bar_figure_specific(arg_value, dff, hierarchy_specific_dropdown, hierarchy_path, tile_title)


def get_bar_figure_specific(arg_value, dff, hierarchy_specific_dropdown, hierarchy_path, tile_title):
    # arg_value[0] = group by (x axis)
    # arg_value[1] = measure type selector
    # arg_value[2] = variable names selector

    # Specialty filtering
    filtered_df = customize_menu_filter(dff, arg_value[1], arg_value[2])

    if not filtered_df.empty:
        # Title setup
        if tile_title:
            title = tile_title
        else:
            # Generate title if there is no user entered title
            if arg_value[0] == 'Variable Names':
                title = '{}: {} vs {}'.format(hierarchy_specific_dropdown, arg_value[1], get_label('Variable Names'))
            else:
                title = '{}: {} vs {}'.format(hierarchy_specific_dropdown, arg_value[1], get_label(
                    'Time')) if hierarchy_specific_dropdown else '{}: {} vs {}'.format(hierarchy_path[-1], arg_value[1],
                                                                                       get_label('Time'))
        title += '<br><sub>Data Accessed on {} </sub>'.format(datetime.date(datetime.now()))

        group_by_item = arg_value[0] != 'Variable Names'

        fig = px.bar(
            title=title,
            data_frame=filtered_df,
            x='Date of Event' if group_by_item else 'Variable Name',
            y='Measure Value',
            color='Variable Name' if group_by_item else 'Partial Period',
            barmode='group')
        fig.update_layout(
            xaxis={'title': get_label('Time') if group_by_item else get_label('Variable Name')},
            yaxis={'title': arg_value[1]},
            legend_title_text=get_label('Variable Name') if group_by_item else get_label('Partial Period'),
            overwrite=True,
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
        fig = set_partial_periods(fig, filtered_df, 'Bar')
        filtered_df['Partial Period'] = filtered_df['Partial Period'].transform(
            lambda j: get_label('TRUE') if j else get_label('FALSE'))

        # Setup custom hover text
        text_keys = ['Date', 'Measure Value', 'Partial Period']
        data_list = ['x', 'y', 'customdata']
        fig.update_traces(
            customdata=filtered_df['Partial Period'],
            hovertemplate=make_hover_template(text_keys, data_list)
        )
    else:
        fig = px.line().update_layout(
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
    graph = dcc.Graph(
        id='graph-display',
        className='fill-container',
        responsive=True,
        config=dict(locale=LANGUAGE),
        figure=fig)
    return graph


def get_bar_figure_multi(arg_value, dff, hierarchy_level_dropdown, hierarchy_path, hierarchy_type, tile_title, df_name):
    # arg_value[0] = xaxis_selector
    # arg_value[1] = yaxis_selector
    # arg_value[2] = measure type selector

    # Specialty filtering
    filtered_df = customize_menu_filter(dff, arg_value[1], arg_value[2])

    group_by_item = arg_value[0] != 'Variable Names'

    if not filtered_df.empty:
        # Title setup
        if tile_title:
            title = tile_title
        else:
            if hierarchy_type == 'Level Filter':
                if arg_value[0] == 'Variable Names':
                    title = '{}: {} vs {}'.format(get_label(hierarchy_level_dropdown), arg_value[1],
                                                  get_label('Variable Names'))
                else:
                    # Whole level graph title
                    title = '{0}: {1} vs {0}'.format(get_label(hierarchy_level_dropdown), arg_value[1])
            elif len(hierarchy_path) != 0:
                # Specific item's children graph title
                if LANGUAGE == 'en':
                    title = '{}\'s {}'.format(hierarchy_path[-1], get_label('Children'))
                else:
                    title = '{} {}'.format(get_label('Children of'), hierarchy_path[-1])
                if arg_value[0] == 'Variable Names':
                    title = title + ': {} vs {}'.format(arg_value[1], get_label('Variable Names'))
                else:
                    title = title + ': {} vs {}'.format(arg_value[1], hierarchy_path[-1])
            else:
                if arg_value[0] == 'Variable Names':
                    title = '{}: {} vs {}'.format(get_label("Root's Children"), arg_value[1],
                                                  get_label('Variable Names'))
                else:
                    # Root's children graph title
                    title = '{}: {} vs {}'.format(get_label("Root's Children"), arg_value[1], get_label('Root'))
        title += '<br><sub>Data Accessed on {} </sub>'.format(datetime.date(datetime.now()))

        # Axis and color logic
        if not group_by_item:
            x_axis = 'Variable Name'
            if hierarchy_type == 'Level Filter':
                color = hierarchy_level_dropdown
            else:
                color = LOADED_DFS[df_name].HIERARCHY_LEVELS[len(hierarchy_path)]
        elif hierarchy_type == 'Level Filter':
            x_axis = hierarchy_level_dropdown
            color = 'Variable Name'
        else:
            x_axis = LOADED_DFS[df_name].HIERARCHY_LEVELS[len(hierarchy_path)]
            color = 'Variable Name'

        fig = px.bar(
            title=title,
            data_frame=filtered_df,
            x=filtered_df[x_axis],
            y='Measure Value',
            color=color,
            barmode='group')
        fig.update_layout(
            xaxis={'title': get_label(x_axis)},
            yaxis={'title': arg_value[1]},
            legend_title_text=get_label(color),
            overwrite=True,
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
        fig = set_partial_periods(fig, filtered_df, 'Bar')
        filtered_df['Partial Period'] = filtered_df['Partial Period'].transform(
            lambda j: get_label('TRUE') if j else get_label('FALSE'))

        # Set custom hover text
        text_keys = ['Measure Value', 'Partial Period']
        data_list = ['y', 'customdata']
        fig.update_traces(
            customdata=filtered_df['Partial Period'],
            hovertemplate=make_hover_template(text_keys, data_list)
        )
    else:
        # if hierarchy toggle set to "Level Filter"
        if hierarchy_type == 'Level Filter':
            # if df empty because no hierarchy level selected, leave titles blank
            if not hierarchy_level_dropdown:
                title = "" if not tile_title else tile_title
                sub_title = "" if not tile_title else "No Data Specified"
            # else, hierarchy level selected but df empty because no data was found
            else:
                title = '{}: {} {}'.format(get_label(hierarchy_level_dropdown), arg_value[0],
                                           get_label('Distribution')) if not tile_title else tile_title
                sub_title = "No Data Found"
        # else, hierarchy toggle set to "Specific Item" with "Graph All in Dropdown" selected
        else:
            # if tile has been manually set, use as title
            if tile_title:
                title = tile_title
            # a specific selection has been made
            elif len(hierarchy_path) != 0:
                # Specific item's children graph title
                if LANGUAGE == 'en':
                    title = '{}\'s {}'.format(hierarchy_path[-1], get_label('Children'))
                else:
                    title = '{} {}'.format(get_label('Children of'), hierarchy_path[-1])
                title = title + ': {} {}'.format(arg_value[0], get_label('Distribution'))
            else:
                # Roots children graph title
                title = '{}: {} {}'.format(get_label("Root's Children"), arg_value[0], get_label('Distribution'))
            sub_title = "No Data Found"

        title += '<br><sub>{} </sub>'.format(sub_title)

        fig = px.line(
            title=title if sub_title != "" else None)
        fig.update_layout(
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')

    graph = dcc.Graph(
        id='graph-display',
        className='fill-container',
        responsive=True,
        config=dict(locale=LANGUAGE),
        figure=fig)
    return graph


def get_box_figure(arg_value, dff, hierarchy_specific_dropdown, hierarchy_level_dropdown, hierarchy_path,
                   hierarchy_type, hierarchy_graph_children, tile_title, df_name):
    # arg_value[0] = measure type selector
    # arg_value[1] = variable selector
    # arg_value[2] = orientation toggle
    # arg_value[3] = data points toggle
    if hierarchy_type == 'Level Filter' or (hierarchy_type == 'Specific Item' and
                                            hierarchy_graph_children == ['graph_children']):
        return get_box_plot_multi(arg_value, dff, hierarchy_level_dropdown, hierarchy_path, hierarchy_type, tile_title,
                                  df_name)
    else:
        return get_box_plot_specific(arg_value, dff, hierarchy_specific_dropdown, hierarchy_path, tile_title)


def get_box_plot_specific(arg_value, dff, hierarchy_specific_dropdown, hierarchy_path, tile_title):
    # arg_value[0] = measure type selector
    # arg_value[1] = variable selector
    # arg_value[2] = orientation toggle
    # arg_value[3] = data points toggle

    # Specialty filtering
    filtered_df = customize_menu_filter(dff, arg_value[0], arg_value[1])

    if not filtered_df.empty:
        # Title setup
        if tile_title:
            title = tile_title
        else:
            title = '{}: {} {}'.format(hierarchy_specific_dropdown, arg_value[0], get_label('Distribution')) \
                if hierarchy_specific_dropdown else '{}: {} {}'.format(
                hierarchy_path[-1], arg_value[0], get_label('Distribution'))
        title += '<br><sub>Data Accessed on {} </sub>'.format(datetime.date(datetime.now()))

        fig = px.box(
            title=title,
            data_frame=filtered_df,
            x='Measure Value' if arg_value[2] == 'Horizontal' else None,
            y='Measure Value' if arg_value[2] == 'Vertical' else None,
            color='Variable Name',
            points='all' if arg_value[3] else False)
        fig.update_layout(
            xaxis={'title': get_label('Measure Value')} if arg_value[2] == 'Horizontal' else None,
            yaxis={'title': get_label('Measure Value')} if arg_value[2] == 'Vertical' else None,
            legend_title_text=get_label('Variable Names'),
            boxgap=0.1,
            boxgroupgap=0.5,
            overwrite=True,
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
        filtered_df['Partial Period'] = filtered_df['Partial Period'].transform(
            lambda j: get_label('TRUE') if j else get_label('FALSE'))

        # Set custom hover text
        text_keys = ['Measure Value', 'Partial Period']
        data_list = ['x', 'customdata'] if arg_value[2] == 'Horizontal' else ['y', 'customdata']
        fig.update_traces(
            customdata=filtered_df['Partial Period'],
            hovertemplate=make_hover_template(text_keys, data_list)
        )
    else:
        fig = px.line().update_layout(
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
    graph = dcc.Graph(
        id='graph-display',
        className='fill-container',
        responsive=True,
        config=dict(locale=LANGUAGE),
        figure=fig)
    return graph


def get_box_plot_multi(arg_value, dff, hierarchy_level_dropdown, hierarchy_path, hierarchy_type, tile_title, df_name):
    # arg_value[0] = measure type selector
    # arg_value[1] = variable selector
    # arg_value[2] = orientation toggle
    # arg_value[3] = data points toggle

    # Specialty filtering
    filtered_df = customize_menu_filter(dff, arg_value[0], arg_value[1])

    if arg_value[2] == 'Horizontal':
        x_axis = 'Measure Value'
        if hierarchy_type == 'Level Filter':
            y_axis = hierarchy_level_dropdown
        else:
            y_axis = LOADED_DFS[df_name].HIERARCHY_LEVELS[len(hierarchy_path)]
    else:
        if hierarchy_type == 'Level Filter':
            x_axis = hierarchy_level_dropdown
        else:
            x_axis = LOADED_DFS[df_name].HIERARCHY_LEVELS[len(hierarchy_path)]
        y_axis = 'Measure Value'

    if not filtered_df.empty:
        # Title setup
        if tile_title:
            title = tile_title
        else:
            if hierarchy_type == 'Level Filter':
                # Whole level graph title
                title = '{}: {} {}'.format(get_label(hierarchy_level_dropdown), arg_value[0], get_label('Distribution'))
            elif len(hierarchy_path) != 0:
                # Specific item's children graph title
                if LANGUAGE == 'en':
                    title = '{}\'s {}'.format(hierarchy_path[-1], get_label('Children'))
                else:
                    title = '{} {}'.format(get_label('Children of'), hierarchy_path[-1])
                title = title + ': {} {}'.format(arg_value[0], get_label('Distribution'))
            else:
                # Roots children graph title
                title = '{}: {} {}'.format(get_label("Root's Children"), arg_value[0], get_label('Distribution'))
        title += '<br><sub>Data Accessed on {} </sub>'.format(datetime.date(datetime.now()))

        fig = px.box(
            title=title,
            data_frame=filtered_df,
            x=x_axis,
            y=y_axis,
            color='Variable Name',
            points='all' if arg_value[3] else False)
        fig.update_layout(
            xaxis={'title': get_label(x_axis)},
            yaxis={'title': get_label(y_axis)},
            legend_title_text=get_label('Variable Names'),
            boxgap=0.1,
            boxgroupgap=0.5,
            overwrite=True,
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
        filtered_df['Partial Period'] = filtered_df['Partial Period'].transform(
            lambda j: get_label('TRUE') if j else get_label('FALSE'))

        # Set custom hover text
        text_keys = ['Measure Value', 'Partial Period']
        data_list = ['x', 'customdata'] if arg_value[2] == 'Horizontal' else ['y', 'customdata']
        fig.update_traces(
            customdata=filtered_df['Partial Period'],
            hovertemplate=make_hover_template(text_keys, data_list)
        )
    else:
        # if hierarchy toggle set to "Level Filter"
        if hierarchy_type == 'Level Filter':
            # if df empty because no hierarchy level selected, leave titles blank
            if not hierarchy_level_dropdown:
                title = "" if not tile_title else tile_title
                sub_title = "" if not tile_title else "No Data Specified"
            # else, hierarchy level selected but df empty because no data was found
            else:
                title = '{}: {} {}'.format(get_label(hierarchy_level_dropdown), arg_value[0],
                                           get_label('Distribution')) if not tile_title else tile_title
                sub_title = "No Data Found"
        # else, hierarchy toggle set to "Specific Item" with "Graph All in Dropdown" selected
        else:
            # if tile has been manually set, use as title
            if tile_title:
                title = tile_title
            # a specific selection has been made
            elif len(hierarchy_path) != 0:
                # Specific item's children graph title
                if LANGUAGE == 'en':
                    title = '{}\'s {}'.format(hierarchy_path[-1], get_label('Children'))
                else:
                    title = '{} {}'.format(get_label('Children of'), hierarchy_path[-1])
                title = title + ': {} {}'.format(arg_value[0], get_label('Distribution'))
            else:
                # Roots children graph title
                title = '{}: {} {}'.format(get_label("Root's Children"), arg_value[0], get_label('Distribution'))
            sub_title = "No Data Found"

        title += '<br><sub>{} </sub>'.format(sub_title)

        fig = px.line(
            title=title if sub_title != "" else None)
        fig.update_layout(
            plot_bgcolor='rgba(0, 0, 0, 0)',
            paper_bgcolor='rgba(0, 0, 0, 0)')
    graph = dcc.Graph(
        id='graph-display',
        className='fill-container',
        responsive=True,
        config=dict(locale=LANGUAGE),
        figure=fig)
    return graph


def get_table_figure(arg_value, df, tile, tile_title):
    # arg_value[0] = tile index
    # arg_value[1] = page_size

    table = {}

    # Clean dataframe to display nicely
    df = df.dropna(how='all', axis=1)

    # If dataframe has a link column Links should be displayed in markdown w/ the form (https://www.---------):
    columns_for_dash_table = []
    for i in df.columns:
        if i == 'Link':
            columns_for_dash_table.append(
                {"name": i, "id": i, "type": 'text', 'presentation': 'markdown', "hideable": True})
        else:
            columns_for_dash_table.append({"name": get_label(i), "id": i, "hideable": True})

    cond_style = []
    for col in df.columns:
        name_length = len(get_label(col))
        pixel = 50 + round(name_length * 6)
        pixel = str(pixel) + "px"
        cond_style.append({'if': {'column_id': col}, 'minWidth': pixel})
    cond_style.append({'if': {'row_index': 'odd'}, 'backgroundColor': 'rgb(248, 248, 248)'})

    if arg_value[1] is None:
        arg_value[1] = 10

    # Create table
    if not df.empty:
        table = html.Div([
            html.Div(style={'height': '30px'}),
            html.Plaintext(tile_title,
                           style={'font-family': 'Open Sans, verdana, arial, sans-serif', 'font-size': '17px',
                                  'white-space': 'pre', 'margin': '0', 'margin-left': '30px',
                                  'cursor': 'default'}),
            html.Sub('Data Accessed on {}'.format(datetime.date(datetime.now())),
                     style={'margin-left': '30px', 'cursor': 'default'}),
            dash_table.DataTable(
                id={'type': 'datatable', 'index': tile},
                columns=columns_for_dash_table,

                page_current=0,
                page_size=int(arg_value[1]),
                page_action="custom",

                filter_action='custom',
                filter_query='',

                sort_action='custom',
                sort_mode='multi',
                sort_by=[],

                cell_selectable=False,

                style_data_conditional=cond_style,

                style_header={'backgroundColor': 'rgb(230, 230, 230)', 'fontWeight': 'bold'},

                style_table={'margin-top': '10px', 'overflow': 'auto'},
            )], style={'height': '90%', 'width': 'auto', 'overflow-y': 'auto', 'overflow-x': 'hidden',
                       'margin-left': '10px', 'margin-right': '10px'})
    return table


# update graph internal - can be called from callbacks or programatically
def __update_graph(df_name, graph_options, graph_type, graph_title, num_periods,
                   period_type,
                   hierarchy_toggle, hierarchy_level_dropdown, hierarchy_graph_children,
                   state_of_display, secondary_type, timeframe,
                   fiscal_toggle, start_year, end_year, start_secondary, end_secondary):
    # Creates a hierarchy trail from the display
    if type(state_of_display) == dict:
        state_of_display = [state_of_display]
    list_of_names = []
    if len(state_of_display) > 0:
        for obj in state_of_display:
            list_of_names.append(obj['props']['children'])

    if hierarchy_toggle == 'Specific Item' and hierarchy_graph_children == ['graph_children']:
        # If at a leaf node then display it's parents data
        string_of_names = "root"
        for x in list_of_names:
            string_of_names += (', {}'.format(x))
        # tree navigation logic
        print(LOADED_DFS[df_name].TREE.get_node(string_of_names).data)
        if not LOADED_DFS[df_name].TREE.get_node(string_of_names).data:
            list_of_names = list_of_names[0:-1]

    # hierarchy specific dropdown selection is last item in list_of_names, otherwise None
    hierarchy_specific_dropdown = list_of_names[-1] if len(list_of_names) > 0 else None

    # If "Last ___ ____" is active and the num_periods is invalid (None), return an empty graph
    if timeframe == 'to-current' and not num_periods:
        filtered_df = pd.DataFrame(columns=LOADED_DFS[df_name].COLUMN_NAMES)
    # else, filter normally
    else:
        filtered_df = data_filter(list_of_names, secondary_type, end_secondary, end_year,
                                  start_secondary, start_year, timeframe, fiscal_toggle, num_periods, period_type,
                                  hierarchy_toggle, hierarchy_level_dropdown, hierarchy_graph_children,
                                  df_name)

    # line graph creation
    if graph_type == 'Line':
        return get_line_figure(graph_options, filtered_df, hierarchy_specific_dropdown, hierarchy_level_dropdown,
                               list_of_names, hierarchy_toggle, hierarchy_graph_children, graph_title, df_name)
    # scatter graph creation
    elif graph_type == 'Scatter':
        return get_scatter_figure(graph_options, filtered_df, hierarchy_specific_dropdown, hierarchy_level_dropdown,
                                  list_of_names, hierarchy_toggle, hierarchy_graph_children, graph_title, df_name)
    # bar graph creation
    elif graph_type == 'Bar':
        return get_bar_figure(graph_options, filtered_df, hierarchy_specific_dropdown, hierarchy_level_dropdown,
                              list_of_names, hierarchy_toggle, hierarchy_graph_children, graph_title, df_name)
    # box plot creation
    elif graph_type == 'Box Plot':
        return get_box_figure(graph_options, filtered_df, hierarchy_specific_dropdown, hierarchy_level_dropdown,
                              list_of_names, hierarchy_toggle, hierarchy_graph_children, graph_title, df_name)
    # table creation
    elif graph_type == 'Table':
        # code to fix shifting
        changed_id = [i['prop_id'] for i in dash.callback_context.triggered][0]
        changed_index = dash.callback_context.inputs_list[2]['id']['index']
        if search(r'\d+', changed_id) and int(search(r'\d+', changed_id).group()) != 4:
            changed_index = int(search(r'\d+', changed_id).group())
        return get_table_figure(graph_options, filtered_df, changed_index, graph_title)
    # catch all
    else:
        return None
