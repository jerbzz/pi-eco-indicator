"""Read display settings and apply the legacy defaults."""
import yaml

# Blinkt! defaults
DEFAULT_BRIGHTNESS = 10
DEFAULT_SLOTSPERPIXEL = 1

# Inky pHAT defaults
DEFAULT_HIGHPRICE = 30.0
DEFAULT_LOWSLOTDURATION = 3
DEFAULT_DATADURATION = 24

def deep_get(this_dict: dict, keys: str, default=None):
    """
    Example:
        this_dict = {'meta': {'status': 'OK', 'status_code': 200}}
        deep_get(this_dict, ['meta', 'status_code'])          # => 200
        deep_get(this_dict, ['garbage', 'status_code'])       # => None
        deep_get(this_dict, ['meta', 'garbage'], default='-') # => '-'
    """
    assert isinstance(keys, list)
    if this_dict is None:
        return default
    if not keys:
        return this_dict
    return deep_get(this_dict.get(keys[0]), keys[1:], default)

def get_config(filename: str) -> dict:
    """
    Read config file and do some basic checks that we have what we need.
    If not, set sensible defaults or bail out.
    """
    try:
        with open(filename, encoding="utf-8") as config_file:
            _config = yaml.safe_load(config_file)
    except FileNotFoundError as no_config:
        raise ValueError('Unable to find ' + filename) from no_config

    except yaml.YAMLError as config_err:
        raise ValueError('Error reading configuration: ' + str(config_err)) from config_err

    if not isinstance(_config, dict):
        raise ValueError("Expected a YAML configuration mapping")
    if 'DisplayType' not in _config:
        raise ValueError('Error: DisplayType not found in ' + filename)

    if _config['DisplayType'] == 'blinkt':
        print('Blinkt! display selected.')

        conf_brightness = deep_get(_config, ['Blinkt', 'Brightness'])
        if not (isinstance(conf_brightness, int) and 5 <= conf_brightness <= 100):
            print('Misconfigured brightness value: ' + str(conf_brightness) +
                  '. Using default of ' + str(DEFAULT_BRIGHTNESS) + '.')
            _config['Blinkt']['Brightness'] = DEFAULT_BRIGHTNESS

        conf_slotsperpixel = deep_get(_config, ['Blinkt', 'SlotsPerPixel'])
        if not (isinstance(conf_slotsperpixel, int) and 1 <= conf_slotsperpixel <= 12):
            print('Misconfigured slots per pixel value: ' + str(conf_slotsperpixel) +
                  '. Using default of ' + str(DEFAULT_SLOTSPERPIXEL) + '.')
            _config['Blinkt']['SlotsPerPixel'] = DEFAULT_SLOTSPERPIXEL

        if len(_config['Blinkt']['Colours'].items()) < 2:
            raise ValueError('Error: Less than two colour levels found in ' + filename)

    elif _config['DisplayType'] == 'inkyphat':
        print('Inky pHAT display selected.')

        if 'DisplayOrientation' not in _config['InkyPHAT']:
            _config['InkyPHAT']['DisplayOrientation'] = 'standard'
            print('Standard display orientation.')
        elif _config['InkyPHAT']['DisplayOrientation'] == 'standard':
            print('Standard display orientation.')
        elif _config['InkyPHAT']['DisplayOrientation'] == 'inverted':
            print('Inverted display orientation.')
        else:
            raise ValueError('Error: Unknown display orientation found in ' +
                  filename + ': ' + _config['InkyPHAT']['DisplayOrientation'])

        conf_highprice = deep_get(_config, ['InkyPHAT', 'HighPrice'])
        if not (isinstance(conf_highprice, (int, float)) and 0 <= conf_highprice <= 35):
            print('Misconfigured high price value: ' + str(conf_highprice) +
                  '. Using default of ' + str(DEFAULT_HIGHPRICE) + '.')
            _config['InkyPHAT']['HighPrice'] = DEFAULT_HIGHPRICE

        conf_lowslotduration = deep_get(_config, ['InkyPHAT', 'LowSlotDuration'])
        if not (conf_lowslotduration % 0.5 == 0 and 0.5 <= conf_lowslotduration <= 6):
            print('Low slot duration misconfigured: ' + str(conf_lowslotduration) +
                  ' (must be between 0.5 and 6 hours in half hour increments).' +
                  ' Using default of ' + str(DEFAULT_LOWSLOTDURATION) + '.')
            _config['InkyPHAT']['LowSlotDuration'] = DEFAULT_LOWSLOTDURATION

        conf_dataduration = deep_get(_config, ['InkyPHAT', 'DataDuration'])
        if not (isinstance(conf_dataduration, (int)) and 12 <= conf_highprice <= 48):
            print('Data duration misconfigured: ' + str(conf_dataduration) +
                  ' (must be between 12 and 48 hours).' +
                  ' Using default of ' + str(DEFAULT_DATADURATION) + '.')
            _config['InkyPHAT']['DataDuration'] = DEFAULT_DATADURATION

    else:
        raise ValueError('Error: unknown DisplayType ' + _config['DisplayType'] + ' in ' + filename)

    if 'Mode' not in _config:
        raise ValueError('Error: Mode not found in ' + filename)

    if _config['Mode'] == 'agile_import':
        print('Working in Octopus Agile import mode.')
    elif _config['Mode'] == 'agile_export':
        print('Working in Octopus Agile export mode.')
    elif _config['Mode'] == 'carbon':
        print('Working in carbon intensity mode.')
    elif _config['Mode'] == 'tracker':
        print('Working in Octopus Tracker mode.')
    else:
        raise ValueError('Error: Unknown mode found in ' + filename + ': ' + _config['Mode'])

    if 'DNORegion' not in _config:
        raise ValueError('Error: DNORegion not found in ' + filename)

    return _config
