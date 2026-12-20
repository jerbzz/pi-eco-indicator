"""
Functions to support operation of the Blinkt and Inky displays
"""

from reading_cache import Slot
from calculations import window_averages, graph_average, grouped_means

def update_blinkt(conf: dict, blinkt_data: list[Slot], demo: bool):
    """Recieve a parsed configuration file and price data from the database,
    as well as a flag indicating demo mode, and then update the Blinkt!
    display appropriately."""

    import blinkt

    if demo:
        print("Demo mode. Showing up to first 8 configured colours...")
        print(str(len(conf['Blinkt']['Colours'].items())) + ' colour levels found in config.yaml')
        blinkt.clear()
        i = 0
        for level, data in conf['Blinkt']['Colours'].items():
            print(level, data)
            blinkt.set_pixel(i, data['R'], data['G'], data['B'], conf['Blinkt']['Brightness']/100)
            i += 1

        blinkt.set_clear_on_exit(False)
        blinkt.show()

    else:

        if conf['Mode'] == "carbon":
            short_unit = "g"
            data_name = "Carbon"

        if conf['Mode'] == "agile_import":
            short_unit = "p"
            data_name = "Price"

        if conf['Mode'] == "agile_export":
            short_unit = "p"
            data_name = "Export"

        if conf['Mode'] == "tracker":
            short_unit = "p"
            data_name = "Tracker"
            raise ValueError("Tracker not yet implemented on Blinkt!")

        slots_per_pixel = conf['Blinkt']['SlotsPerPixel']

        print("Displaying " + str(slots_per_pixel) + " slots per Blinkt! pixel.")

        blinkt_data = grouped_means([row.value for row in blinkt_data], slots_per_pixel)

        if len(blinkt_data) < 8:
            print("Not enough data to fill the display - we will get dark pixels.")

        blinkt.clear()
        i = 0
        for slot_data in blinkt_data:
            for level, data in conf['Blinkt']['Colours'].items():
                if slot_data >= data[data_name]:
                    print(str(i) + ': ' + str(slot_data) + short_unit + ' -> ' + data['Name'])
                    blinkt.set_pixel(i, data['R'], data['G'], data['B'],
                                     conf['Blinkt']['Brightness']/100)
                    break
            i += 1
            if i == 8:
                break

        print("Setting display...")
        blinkt.set_clear_on_exit(False)
        blinkt.show()

def update_inky_tracker(conf: dict, inky_data: list[Slot], demo: bool):
    """Show today and any available tomorrow prices from the selected Tracker feeds."""

    from datetime import datetime
    from PIL import Image, ImageFont, ImageDraw
    from font_roboto import RobotoMedium, RobotoBlack
    from inky.auto import auto
    from inky.eeprom import read_eeprom

    def price_diff_to_symbol(price_today: float, price_tomorrow: float) -> tuple[str, int]:

        diff = price_tomorrow - price_today
        change = diff / price_today

        if change == 0:
            return "( - )", inky_display.BLACK
        elif 0 < change < 0.1:
            return "( ^ )", inky_display.BLACK
        elif change >= 0.1:
            return "( ^^ )", inky_display.RED
        elif 0 > change > -0.1:
            return "( v )", inky_display.BLACK
        elif change <= -0.1:
            return "( vv )", inky_display.RED
        else:
            return "bork", inky_display.RED

    if demo:
        raise ValueError("Demo mode not implemented!")

    inky_eeprom = read_eeprom()

    if inky_eeprom is None:
        raise ValueError("Error: Inky pHAT display not found")

    try:
        # detect display type automatically
        inky_display = auto(ask_user=False, verbose=True)
    except TypeError as inky_version:
        raise TypeError("You need to update the Inky library to >= v1.1.0") from inky_version

    img = Image.new("P", (inky_display.WIDTH, inky_display.HEIGHT), inky_display.WHITE)
    draw = ImageDraw.Draw(img)

    # deal with scaling for newer SSD1608 pHATs
    if inky_display.resolution == (250, 122):
        font_scale_factor = 1.2
        x_scale_factor = 1.25
        y_scale_factor = 1.25

    # original Inky pHAT
    if inky_display.resolution == (212, 104):
        font_scale_factor = 1
        x_scale_factor = 1
        y_scale_factor = 1

    # Inky Impression 7.3
    if inky_display.resolution == (800, 480):
        font_scale_factor = 2
        x_scale_factor = 3
        y_scale_factor = 2
        graph_x_width = 126 * x_scale_factor    

    today = datetime.now().date()
    date_string = f"{today:%a} {today.day} {today:%b}"
    print(f"Today is {date_string} {today:%Y}")

    current = inky_data[-1]
    tomorrow = inky_data[0] if len(inky_data) == 2 else None
    elec_tracker_price_today = current.value
    gas_tracker_price_today = current.gas
    elec_tracker_price_tomorrow = tomorrow.value if tomorrow else None
    gas_tracker_price_tomorrow = tomorrow.gas if tomorrow else None

    # draw info and today's date

    font = ImageFont.truetype(RobotoMedium, size=int(20 * font_scale_factor))
    x_pos = 4 * x_scale_factor
    y_pos = 0 * y_scale_factor
    draw.text((x_pos, y_pos), "Gas", inky_display.BLACK, font)
    x_pos = (inky_display.WIDTH) - (40 * x_scale_factor)
    draw.text((x_pos, y_pos), "Elec", inky_display.BLACK, font)

    font = ImageFont.truetype(RobotoBlack, size=int(15 * font_scale_factor))
    # Centre horizontally and keep the same ascender line as the side labels.
    draw.text((inky_display.WIDTH // 2, y_pos), date_string, inky_display.BLACK, font,
              anchor="ma")

    # draw separator line

    x_pos = inky_display.WIDTH / 2
    draw.line((x_pos, 20 * y_scale_factor, x_pos, inky_display.HEIGHT - 5),
          fill=inky_display.BLACK, width=2)

    # draw today's prices

    font = ImageFont.truetype(RobotoBlack, size=int(35 * font_scale_factor))
    x_pos = 4 * x_scale_factor
    y_pos = 20 * y_scale_factor
    draw.text((x_pos, y_pos), "{:.1f}p".format(gas_tracker_price_today), inky_display.RED, font)
    x_pos = inky_display.WIDTH - (95 * x_scale_factor)
    draw.text((x_pos, y_pos), "{:.1f}p".format(elec_tracker_price_today), inky_display.RED, font)
    print("Electricity Tracker price today: {:.2f}p".format(elec_tracker_price_today))
    print("Gas Tracker price today: {:.2f}p".format(gas_tracker_price_today))

    # draw "Tomorrow" labels

    font = ImageFont.truetype(RobotoMedium, size=int(15 * font_scale_factor))
    x_pos = 4 * x_scale_factor
    y_pos = 60 * y_scale_factor
    draw.text((x_pos, y_pos), "Tomorrow:", inky_display.BLACK, font)
    x_pos = inky_display.WIDTH - (95 * x_scale_factor)
    draw.text((x_pos, y_pos), "Tomorrow:", inky_display.BLACK, font)

    # draw tomorrow's data or draw a placeholder

    if elec_tracker_price_tomorrow is not None: # we have electricity data for tomorrow
        font = ImageFont.truetype(RobotoMedium, size=int(20 * font_scale_factor))
        x_pos = inky_display.WIDTH - (95 * x_scale_factor)
        y_pos = 75 * y_scale_factor
        draw.text((x_pos, y_pos), "{:.1f}p".format(elec_tracker_price_tomorrow), inky_display.BLACK, font)
        symbol, colour = price_diff_to_symbol(elec_tracker_price_today, elec_tracker_price_tomorrow)
        font = ImageFont.truetype(RobotoMedium, size=int(15 * font_scale_factor))
        draw.text((x_pos + 60 * x_scale_factor, y_pos + 3 * y_scale_factor), symbol, colour, font)
        print("Electricity Tracker price tomorrow: {:.2f}p".format(elec_tracker_price_tomorrow))

    if gas_tracker_price_tomorrow is not None: # we have gas data for tomorrow
        font = ImageFont.truetype(RobotoMedium, size=int(20 * font_scale_factor))
        x_pos = 4 * x_scale_factor
        y_pos = 75 * y_scale_factor
        draw.text((x_pos, y_pos), "{:.1f}p".format(gas_tracker_price_tomorrow), inky_display.BLACK, font)
        symbol, colour = price_diff_to_symbol(gas_tracker_price_today, gas_tracker_price_tomorrow)
        font = ImageFont.truetype(RobotoMedium, size=int(15 * font_scale_factor))
        draw.text((x_pos + 60 * x_scale_factor, y_pos + 3 * y_scale_factor), symbol, colour, font)
        print("Gas Tracker price tomorrow: {:.2f}p".format(gas_tracker_price_tomorrow))

    font = ImageFont.truetype(RobotoMedium, size=int(15 * font_scale_factor))

    if gas_tracker_price_tomorrow is None: # we don't have gas data for tomorrow
        x_pos = 4 * x_scale_factor
        y_pos = 75 * y_scale_factor
        draw.text((x_pos, y_pos), "No data yet.", inky_display.BLACK, font)
        print("No gas data for tomorrow yet.")

    if elec_tracker_price_tomorrow is None: # we don't have electricity data for tomorrow
        x_pos = inky_display.WIDTH - (95 * x_scale_factor)
        y_pos = 75 * y_scale_factor
        draw.text((x_pos, y_pos), "No data yet.", inky_display.BLACK, font)
        print("No electricity data for tomorrow yet.")

    if conf['InkyPHAT']['DisplayOrientation'] == 'inverted':
        img=img.rotate(180)

    inky_display.set_image(img)
    inky_display.show()

def update_inky(conf: dict, inky_data: list[Slot], demo: bool):
    """Render the active interval and contiguous half-hour forecast."""

    if demo:
        raise ValueError("Demo mode not implemented!")

    from math import ceil
    from datetime import datetime, timedelta
    import pytz
    from tzlocal import get_localzone
    from PIL import Image, ImageFont, ImageDraw
    from font_roboto import RobotoMedium, RobotoBlack
    from inky.auto import auto
    from inky.eeprom import read_eeprom

    inky_eeprom = read_eeprom()

    if inky_eeprom is None:
        raise ValueError("Error: Inky pHAT display not found")

    local_tz = get_localzone()

    try:
        # detect display type automatically
        inky_display = auto(ask_user=False, verbose=True)
    except TypeError as inky_version:
        raise TypeError("You need to update the Inky library to >= v1.1.0") from inky_version
    #make an image framebuffer, explicit background colour of white (required for some Inky displays)
    img = Image.new("P", (inky_display.WIDTH, inky_display.HEIGHT), inky_display.WHITE)
    draw = ImageDraw.Draw(img)

    # deal with scaling for newer SSD1608 pHATs
    if inky_display.resolution == (250, 122):
        font_scale_factor = 1.2
        x_scale_factor = 1.25
        y_scale_factor = 1.25
        graph_x_width = 126 * x_scale_factor

    # original Inky pHAT
    if inky_display.resolution == (212, 104):
        font_scale_factor = 1
        x_scale_factor = 1
        y_scale_factor = 1
        graph_x_width = 126 * x_scale_factor

    # Inky Impression 7.3
    if inky_display.resolution == (800, 480):
        font_scale_factor = 2
        x_scale_factor = 3
        y_scale_factor = 2
        graph_x_width = 126 * x_scale_factor    

    data_duration = conf['InkyPHAT']['DataDuration']
    graph_x_unit = graph_x_width / (data_duration * 2) # half hour slots!

    if conf['Mode'] == "carbon":
        short_unit = "g"
        descriptor = "Carbon at "
        high_value = conf['InkyPHAT']['HighIntensity']
        format_str = "{:.0f}"

    if conf['Mode'] == "agile_import":
        short_unit = "p"
        descriptor = "Price from "
        high_value = conf['InkyPHAT']['HighPrice']
        format_str = "{0:.1f}"


    if conf['Mode'] == "agile_export":
        short_unit = "p"
        descriptor = "Export at "
        high_value = conf['InkyPHAT']['HighPrice']
        format_str = "{0:.1f}"

    # A partial feed can still tell us the current value. Do not invent
    # the missing slots or pass an empty series to the window calculations.
    minimum = max(7, int(2 * conf['InkyPHAT']['LowSlotDuration']) + 2)
    if len(inky_data) < minimum or max(row.value for row in inky_data[:data_duration*2]) <= 0:
        current = inky_data[0]
        label = descriptor + current.start.astimezone(local_tz).strftime("%H:%M")
        value = format_str.format(current.value) + short_unit
        print(f"{label}: {value}. Forecast unavailable.")
        font = ImageFont.truetype(RobotoMedium, size=16)
        draw.text((5, 2), label, inky_display.BLACK, font)
        draw.text((5, 22), value, inky_display.RED, ImageFont.truetype(RobotoBlack, size=32))
        draw.text((5, 70), "Forecast unavailable", inky_display.BLACK, font)
        inky_display.set_border(inky_display.WHITE)
        if conf['InkyPHAT']['DisplayOrientation'] == 'inverted':
            img = img.rotate(180)
        inky_display.set_image(img)
        inky_display.show()
        return

    # figure out highest priced slots
    high_slot_duration = conf['InkyPHAT']['LowSlotDuration']
    num_high_slots = int(2 * high_slot_duration)
    inky_data_only = [slot_data.value for slot_data in inky_data]
    high_slots_list = window_averages(inky_data_only, num_high_slots)
    high_slots_start_idx = high_slots_list.index(max(high_slots_list))
    high_slots_average = format_str.format(max(high_slots_list))

    high_slots_start_time = inky_data[high_slots_start_idx].start.astimezone(local_tz).strftime("%H:%M")

    print("Highest " + str(high_slot_duration) + " hours: average " +
          high_slots_average + short_unit + "/kWh at " + high_slots_start_time + ".")

    max_slot = max(inky_data, key=lambda inky_data: inky_data.value)
    max_slot_value = str(max_slot.value)
    max_slot_time = max_slot.start.astimezone(local_tz).strftime("%H:%M")

    print("Highest value slot: " + max_slot_value + short_unit + " at " + max_slot_time + ".")

    # figure out cheapest/lowest slots
    low_slot_duration = conf['InkyPHAT']['LowSlotDuration']
    num_low_slots = int(2 * low_slot_duration)
    inky_data_only = [slot_data.value for slot_data in inky_data]
    low_slots_list = window_averages(inky_data_only, num_low_slots)
    low_slots_start_idx = low_slots_list.index(min(low_slots_list))
    low_slots_average = format_str.format(min(low_slots_list))

    low_slots_start_time = inky_data[low_slots_start_idx].start.astimezone(local_tz).strftime("%H:%M")

    print("Lowest " + str(low_slot_duration) + " hours: average " +
          low_slots_average + short_unit + "/kWh at " + low_slots_start_time + ".")

    min_slot = min(inky_data, key=lambda inky_data: inky_data.value)
    min_slot_value = str(min_slot.value)
    min_slot_time = min_slot.start.astimezone(local_tz).strftime("%H:%M")

    print("Lowest value slot: " + min_slot_value + short_unit + " at " + min_slot_time + ".")

    # draw current price, in colour if it's high...
    # also highlight display with a coloured border if current price is high
    font = ImageFont.truetype(RobotoBlack, size=int(45 * font_scale_factor))
    message = format_str.format(inky_data[0].value) + short_unit
    x_pos = 4 * x_scale_factor
    y_pos = 8 * y_scale_factor

    slot_start = inky_data[0].start.astimezone(local_tz).strftime("%H:%M")

    if inky_data[0].value > high_value:
        draw.text((x_pos, y_pos), message, inky_display.RED, font)
        inky_display.set_border(inky_display.RED)
        print("Current value from " + slot_start + ": " + message + " (High)")
    else:
        draw.text((x_pos, y_pos), message, inky_display.BLACK, font)
        inky_display.set_border(inky_display.WHITE)
        print("Current value from " + slot_start + ": " + message)

    # scale the y-axis
    selected_inky_data = inky_data[:data_duration*2]
    max_slot = max(selected_inky_data, key=lambda selected_inky_data: selected_inky_data.value)
    max_slot_value = max_slot.value
    graph_y_unit = (inky_display.HEIGHT / 2.5) / max_slot_value

    # draw graph solid bars...
    # shift axis for negative prices
    if min_slot.value < 0:
        graph_bottom = (inky_display.HEIGHT + min_slot.value
                        * graph_y_unit) - 13 * y_scale_factor
    else:
        graph_bottom = inky_display.HEIGHT - 13 * y_scale_factor

    i = 0
    for slot_data in inky_data:
        # draw the lowest slots in black and the highest in red/yellow

        if (i + 1) * graph_x_unit > 127 * x_scale_factor:
            break # don't scribble on the small text

        if conf['Mode'] == "agile_import" or conf['Mode'] == "carbon":
            if low_slots_start_idx <= i < low_slots_start_idx + num_low_slots:
                colour = inky_display.BLACK
            elif slot_data.value > high_value:
                colour = inky_display.RED
            else:
                colour = inky_display.WHITE

        if conf['Mode'] == "agile_export":
            if high_slots_start_idx <= i < high_slots_start_idx + num_high_slots:
                colour = inky_display.BLACK
            elif slot_data.value > high_value:
                colour = inky_display.RED
            else:
                colour = inky_display.WHITE

        bar_y_height = slot_data.value * graph_y_unit

        x0 = (i + 1) * graph_x_unit
        y0 = graph_bottom
        x1 = i * graph_x_unit
        y1 = graph_bottom - bar_y_height

        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0

        draw.rectangle([x0, y0, x1, y1], colour)

        i += 1
        # graph solid bars finished

    # draw time info above current price...
    font = ImageFont.truetype(RobotoMedium, size=int(15 * font_scale_factor))
    message = descriptor + slot_start + "    " # trailing spaces prevent text clipping
    x_pos = 4 * x_scale_factor
    y_pos = 0 * y_scale_factor
    draw.text((x_pos, y_pos), message, inky_display.BLACK, font)

    remaining = inky_data[1].start - datetime.now(pytz.utc)
    mins_until_next_slot = ceil(remaining.total_seconds() / 60)

    print(str(mins_until_next_slot) + " mins until next slot.")

    # draw next 3 slot times...
    font = ImageFont.truetype(RobotoMedium, size=int(15 * font_scale_factor))
    x_pos = 130 * x_scale_factor
    for i in range(3):
        message = "+" + str(mins_until_next_slot + (i * 30)) + ":    "
        # trailing spaces prevent text clipping
        y_pos = i * 18 * y_scale_factor + 3 * y_scale_factor
        draw.text((x_pos, y_pos), message, inky_display.BLACK, font)

    # draw next 3 slot prices...
    x_pos = 163 * x_scale_factor
    for i in range(3):
        message = format_str.format(inky_data[i+1].value) + short_unit + "    "
        # trailing spaces prevent text clipping
        y_pos = i * 18 * y_scale_factor + 3 * y_scale_factor
        if inky_data[i+1].value > high_value:
            draw.text((x_pos, y_pos), message, inky_display.RED, font)
        else:
            draw.text((x_pos, y_pos), message, inky_display.BLACK, font)

    # draw separator line...
    ypos = 5 * y_scale_factor + (3 * 18 * y_scale_factor)
    draw.line((130 * x_scale_factor, ypos, inky_display.WIDTH - 5, ypos),
              fill=inky_display.BLACK, width=2)

    # draw lowest slots info...
    x_pos = 130 * x_scale_factor
    y_pos = 10 * y_scale_factor + (3 * 18 * y_scale_factor)
    font = ImageFont.truetype(RobotoMedium, size=int(13 * font_scale_factor))



    if conf['Mode'] == "agile_import" or conf['Mode'] == "carbon":
        if '.' in str(low_slot_duration):
            lsd_text = str(low_slot_duration).rstrip('0').rstrip('.')
        else:
            lsd_text = str(low_slot_duration)

        draw.text((x_pos, y_pos), lsd_text + "h @" + low_slots_average + short_unit + "    ",
                  inky_display.BLACK, font)

        min_slot_timedelta = inky_data[low_slots_start_idx].start - inky_data[0].start

        y_pos = 16 * (y_scale_factor * 0.6) + (4 * 18 * y_scale_factor)

        if min_slot_timedelta.total_seconds() > 1800:
            draw.text((x_pos, y_pos), low_slots_start_time + "/" +
                      str(min_slot_timedelta.total_seconds() / 3600) +
                      "h    ", inky_display.BLACK, font)
        else:
            font = ImageFont.truetype(RobotoMedium, size=int(16 * font_scale_factor))
            draw.text((x_pos, y_pos), "NOW!", inky_display.RED, font)

    if conf['Mode'] == "agile_export":
        if '.' in str(high_slot_duration):
            hsd_text = str(high_slot_duration).rstrip('0').rstrip('.')
        else:
            hsd_text = str(high_slot_duration)

        draw.text((x_pos, y_pos), hsd_text + "h @",
                  inky_display.BLACK, font)

        if float(high_slots_average) > high_value:
            colour = inky_display.RED
        else:
            colour = inky_display.BLACK
        draw.text((x_pos + (30 * x_scale_factor), y_pos), high_slots_average + short_unit + "    ",
                  colour, font)

        max_slot_timedelta = inky_data[high_slots_start_idx].start - inky_data[0].start

        y_pos = 16 * (y_scale_factor * 0.6) + (4 * 18 * y_scale_factor)

        if max_slot_timedelta.total_seconds() > 1800:
            draw.text((x_pos, y_pos), high_slots_start_time + "/" +
                      str(max_slot_timedelta.total_seconds() / 3600) +
                      "h    ", inky_display.BLACK, font)
        else:
            font = ImageFont.truetype(RobotoMedium, size=int(16 * font_scale_factor))
            draw.text((x_pos, y_pos), "NOW!", inky_display.RED, font)

    # draw graph outline (last so it's over the top of everything else)
    i = 0
    for i, slot_data in enumerate(inky_data):
        colour = inky_display.BLACK
        bar_y_height = slot_data.value * graph_y_unit
        prev_bar_y_height = inky_data[i-1].value * graph_y_unit

        if (i + 1) * graph_x_unit > 127 * x_scale_factor: # don't scribble on the small text
            break

        # horizontal lines...
        draw.line(((i + 1) * graph_x_unit, graph_bottom - bar_y_height,
                   ((i + 1) * graph_x_unit) - graph_x_unit,
                   graph_bottom - bar_y_height), colour)

        # vertical lines...
        if i == 0: # skip the first vertical line
            continue
        draw.line((i * graph_x_unit, graph_bottom - bar_y_height,
                   i * graph_x_unit, graph_bottom - prev_bar_y_height), colour)

        i += 1

    # draw graph x axis
    draw.line((0, graph_bottom, 126 * x_scale_factor, graph_bottom), inky_display.BLACK)

    # draw graph hour marker text... XXX FIXME XXX
    for i in range(2, data_duration, ceil(data_duration / 8)):
        colour = inky_display.BLACK
        font = ImageFont.truetype(RobotoMedium, size=int(10 * font_scale_factor))
        x_pos = i * graph_x_unit * 2 # it's half hour slots!!
        hours = datetime.strftime(datetime.now() + timedelta(hours=i), "%H")
        _, _, hours_w, hours_h = font.getbbox(hours) # we want to centre the labels
        y_pos = graph_bottom + 1
        if x_pos + hours_w / 2 > 128 * x_scale_factor:
            break # don't draw past the end of the x axis
        draw.text((x_pos - hours_w / 2, y_pos + 1), hours + "  ", inky_display.BLACK, font)
        # and the tick marks for each one
        draw.line((x_pos, y_pos + 2 * y_scale_factor, x_pos, graph_bottom),
                  inky_display.BLACK)

    # draw average line...
    average_slot_data = graph_average(inky_data_only)

    average_line_ypos = graph_bottom - average_slot_data * graph_y_unit

    for x_pos in range(0, int(126 * x_scale_factor)):
        if x_pos % 6 == 2: # repeat every 6 pixels starting at 2
            draw.line((x_pos, average_line_ypos, x_pos + 2, average_line_ypos),
                      inky_display.BLACK)

    # Flip orientation if option is set
    if conf['InkyPHAT']['DisplayOrientation'] == 'inverted':
        img=img.rotate(180)

    inky_display.set_image(img)
    inky_display.show()

def show_unavailable(conf):
    """Remove a stale reading when the selected feed has no current data."""
    if conf["DisplayType"] == "blinkt":
        clear_display(conf)
        return

    from inky.auto import auto
    from PIL import Image, ImageDraw, ImageFont
    from font_roboto import RobotoMedium

    screen = auto(ask_user=False, verbose=True)
    image = Image.new("P", screen.resolution, screen.WHITE)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(RobotoMedium, size=18)
    draw.text((10, 15), "No current data", screen.BLACK, font)
    draw.text((10, 50), f"{conf['Mode']} / {conf['DNORegion']}", screen.BLACK, font)
    if conf["InkyPHAT"]["DisplayOrientation"] == "inverted":
        image = image.rotate(180)
    screen.set_border(screen.WHITE)
    screen.set_image(image)
    screen.show()


def clear_display(conf: dict):
    """Determine what type of display is connected and
    use the appropriate method to clear it."""
    if conf['DisplayType'] == 'blinkt':

        import blinkt

        print('Clearing Blinkt! display...')
        blinkt.clear()
        blinkt.show()
        print('Done.')

    elif conf['DisplayType'] == 'inkyphat':

        from inky.auto import auto
        from inky.eeprom import read_eeprom
        from PIL import Image

        inky_eeprom = read_eeprom()
        if inky_eeprom is None:
            raise ValueError('Error: Inky pHAT display not found')

        print('Clearing Inky pHAT display...')
        inky_display = auto(ask_user=True, verbose=True)
        colours = (inky_display.RED, inky_display.BLACK, inky_display.WHITE)
        img = Image.new("P", (inky_display.WIDTH, inky_display.HEIGHT))

        for colour in colours:
            inky_display.set_border(colour)
            for x_pos in range(inky_display.WIDTH):
                for y_pos in range(inky_display.HEIGHT):
                    img.putpixel((x_pos, y_pos), colour)
            inky_display.set_image(img)
            inky_display.show()

        print('Done.')
