from copy import deepcopy, copy

from inspect import getfullargspec
from dataclasses import  dataclass, field
from _datetime import datetime
from typing import List, ClassVar
import numpy as np
from typing_extensions import Reader

from oceantracker.util import  time_util, basic_util

crumb_seperator= ' >> '



def merge_params_with_defaults(params, default_params, msg_logger, caller=None, check_keys=True):
    '''Merge nested parameters with defaults.

    Default dict items must be a parameter checker instance or a nested param dict.
    With check_keys=True (default) the given keys, including those of nested param dicts, are checked first:
    unknown keys and obsolete parameters are errors, deprecated parameters give a strong warning.
    A nested default dict containing control_key_allow_unknown_keys=True accepts keys it does not define.
    check_keys=False skips all key checks, eg while trying out candidate readers,
    the caller must then check the keys itself, eg with check_param_keys
    or, as setup_reader does for the found reader, by merging again with check_keys=True.
    '''
    if params is None : params ={}
    given_params = deepcopy(params)
    if type(params) not in[dict, int] :
        msg_logger.msg('Params must be a dictionary or list of parameter dict,  got type=' + str(type(params)),
                       caller=caller,error= True)
    if type(default_params) != dict:
        msg_logger.msg(f'Default_params must be a dictionary,  got type={str(type(default_params))}',
                       error= True,caller=caller)

    # check given keys before merging, so a misspelled required parameter is reported
    # as a misspelling, rather than as a missing required parameter
    # nested param dicts are checked here too, so nested merges below do not check again
    if check_keys and type(params) == dict:
        check_param_keys(given_params, default_params, msg_logger, caller=caller)

    # find which keys/params are obsolete and the remainder
    obsolete_params = [key for key, item in default_params.items() if isinstance(item, _ParameterBaseDataClassChecker) and item.obsolete]
    possible_params = [key for key, item in default_params.items() if key not in obsolete_params]

    # loop over non-obsolete default keys
    for key in possible_params:
        if key.startswith('control_key'): continue # ignore these keys here
        item = default_params[key]
        msg =f'Parameter "{key}"'
        if key not in params: params[key] = None  # add None /not given if not present

        if isinstance(item,ReaderMapAlternativesChecker):
            continue  # if not user given, delay merge till variables in file are known, tp check against alternatines

        elif isinstance(item,_ParameterBaseDataClassChecker):
            # do merge with defaults
            params[key] = item.get_value(key, params[key], msg_logger, caller)

        elif type(item) == dict:
            # nested param dict
            params[key] = merge_params_with_defaults(params[key], item,   msg_logger, caller=caller, check_keys=False)

        elif type(item) == list:
            # a nested list of  param dict
            for n in enumerate(item):
                item[n] = merge_params_with_defaults(params[key], item[n], msg_logger)
        else:
            msg_logger.msg(f'{msg},merge_params_with_defaults items in default dictionary can be ParamDictValueChecker, ParameterListChecker, or a nested param dict',
                          error = True, caller=caller)

    return params

def check_param_keys(given_params, default_params, msg_logger, caller=None, crumbs=''):
    '''Check the keys of user given params, and those of their nested param dicts, against default_params.
    Unknown keys and obsolete parameters are errors, deprecated parameters given a value give a strong warning.
    A nested default dict containing control_key_allow_unknown_keys=True accepts keys it does not define.
    '''
    if type(given_params) != dict or type(default_params) != dict: return

    allow_unknown_keys = default_params.get('control_key_allow_unknown_keys', False) is True

    # possible values to suggest for unknown keys, without obsolete, deprecated or control keys
    known = [key for key, item in default_params.items()
             if not str(key).startswith('control_key')
             and not (isinstance(item, _ParameterBaseDataClassChecker) and (item.obsolete or item.deprecated))]

    for key, value in given_params.items():
        msg = f'Parameter "{crumbs}{key}"'
        item = default_params.get(key)
        if key not in default_params or str(key).startswith('control_key'):
            # control keys are only set in defaults, never by users
            if not allow_unknown_keys or str(key).startswith('control_key'):
                msg_logger.spell_check(msg + ' is not recognised', str(key), known, caller=caller)

        elif isinstance(item, _ParameterBaseDataClassChecker) and item.obsolete:
            msg_logger.msg(msg + ' is obsolete', hint=item.doc_str, error=True, caller=caller)

        elif isinstance(item, _ParameterBaseDataClassChecker) and item.deprecated:
            # merged params hold every deprecated key with its default, so only warn if a value is given
            if value is not None:
                msg_logger.msg(msg + ' is deprecated and will be deleted in future versions',
                               hint=item.doc_str, strong_warning=True, caller=caller)

        elif type(item) == dict:
            check_param_keys(value, item, msg_logger, caller=caller, crumbs=f'{crumbs}{key}{crumb_seperator}')

@dataclass
class _ParameterBaseDataClassChecker():

    default: field(default=None, metadata={"required": True})


    def __post_init__(self):
        pass
    def get_default(self):
        return self.default

    def asdict(self): return self.__dict__

    def get_value(self, key, user_param, msg_logger, caller):
        # get value from ParamDictValueChecker after basic checks
        # check if trying to set obsolete param
        if user_param is None:
            if self.is_required:
                msg_logger.msg(f'Required parameter: must set parameter "{key}"',
                    hint=f'Variable description:{self.doc_str} , units= {self.units} ',
                               error=True, caller=caller)
                return None
            else:
                value = self.get_default()
        else:
            # check the user given value
            value = self.check_value(key, user_param, msg_logger, caller)

        return value


# for settings PVC, the recognised types that a parameter can contain
# and what types can be converted to each fundamental type
_fundamental_types= {str:(str,),
                float:(float, int, np.floating, np.integer),
                int : (int, np.integer),
                bool: (bool, np.bool_),
                     dict: (dict, ),
                     None: (None,)
                }

@dataclass
class ParamValueChecker(_ParameterBaseDataClassChecker):
    data_type: any = None  # must be second
    expert: bool = False
    obsolete: bool = False
    deprecated:bool = False
    is_required: bool = False
    doc_str : str = None
    units: str = None
    min: float = None
    max: float = None
    possible_values: list = None

    def __post_init__(self):
        super().__post_init__()

        ok = list(_fundamental_types.keys())
        # ensure it is one of known fundamental types that can be checked
        if self.data_type not in ok:
            s= f'Given type "{str(self.data_type)}" is not currently one of  the fundamental parameter checker can work with'
            basic_util.CodingError(s, hint=f'Must be one  of {ok}' ,
                    info=f'class {self.__class__.__name__}(default value, data_type,...)')

        # add information for booleans
        if type(self.default) == bool:
            self.possible_values = [True, False]

        if self.possible_values is not None and type(self.possible_values) != list:
            self.possible_values = [self.possible_values]

    def check_value(self,key, value, msg_logger,  caller):
        msg = f'Parameter "{key}"'

        # check type
        if not isinstance(value,_fundamental_types[self.data_type]):
            msg_logger.msg(f'{msg}, is not required data type, got type {type(value)}, value given =  {str(value)}',
                           hint =f'Must be one of types {_fundamental_types[self.data_type]}',
                           caller=caller, error=True)

        if self.possible_values is not None and value not in self.possible_values:
            msg_logger.msg(f'{msg}, unexpected value="{str(value)}"',
                           hint=f'Must be one of {str(self.possible_values)}',
                           caller=caller, error=True)

        # check max/mins
        if self.data_type in [ float, int]:
            if self.min is not None and value < self.min:
                msg_logger.msg(f'{msg}, value {str(value)} must  be greater than {str(self.min)}', caller=caller, error=True)
            if self.max is not None and value > self.max:
                msg_logger.msg(f'{msg}, value {str(value)} must  be less than {str(self.max)}', caller=caller, error=True)

        return self.data_type(value) # return value as required type

@dataclass
class ParameterTimeChecker(_ParameterBaseDataClassChecker):
    possible_types: List =  field(default_factory=lambda: [str, float, np.datetime64,int, np.float64, np.float32])
    expert : bool= False
    deprecated: bool = False
    obsolete: bool = False
    is_required: bool = False
    doc_str : str = None
    units: str = 'ISO8601  date as string eg. "2017-01-01T00:30:00",np.datetime64, or float of seconds since 1/1/1970'
    def check_value(self, key, value, msg_logger,  caller):

        msg = f'Parameter "{key}"'
        try:
            if type(value) == str:
                return time_util.isostr_to_seconds(value) # convert iso string
            if type(value) in [int, float,  np.float64, np.float32]:
                return float(value)
            if type(value) == np.datetime64:
                return time_util.datetime64_to_seconds(value)

            #should never get here
            msg_logger.msg(f'{msg }, unexpected value = "{str(value)}", type = "{str(type(value))}"', caller=caller,
                           hint= f'Must be {self.units}',
                           error=True)

        except Exception as e:
                msg_logger.msg( f'{msg }, failed to convert to date got value = "{str(value)}", type = "{str(type(value))}"',caller= caller,
                                hint=f'Must be {self.units}', error=True, exception=e)
        pass

@dataclass
class ParameterListChecker(ParamValueChecker):
    # below relate to a list and its contents
    # list must be all the same fundamental type
    possible_types: List = field(default_factory=lambda: [])

    make_list_unique: bool = False
    fixed_len: int = None
    min_len: int = 0

    def get_default(self):
        return [] if self.default is None else self.default

    def check_value(self,key, values, msg_logger, caller):
        # check out elements of list
        msg = f'Parameter "{key}"'
        pass

        # make arrays lists
        if isinstance(values, np.ndarray): values=values.tolist()

        if type(values) != list:
            msg_logger.msg(f'{msg}, must be  of type list',
                           hint=f'got type={str(type(values))}', caller=caller, error=True)
            return values
        # check length
        if self.fixed_len is not None and len(values) != self.fixed_len:
            msg_logger.msg(f'{msg}, list must be  exactly {self.fixed_len:d} long',
                           hint= f'got list length={len(values) }, with {str(values)}', caller=caller, error=True)
        if values is not None and len(values) < self.min_len:
            msg_logger.msg(f'{msg}, list must be  at least {self.fixed_len:d} long',
                           hint= f'got list length={len(values) }', caller=caller, error=True)

        # check each value in list and convert to fundamental types in parent checker
        for n, v in enumerate(values):
            values[n] = super().check_value(key, v, msg_logger,  caller)

        if self.make_list_unique:
            values = list(set(values))

        return values


@dataclass
class ParameterCoordsChecker(_ParameterBaseDataClassChecker):
    possible_types: List =  field(default_factory=lambda: [str, float, np.datetime64,int, np.float64, np.float32])
    expert : bool= False
    deprecated: bool = False
    obsolete: bool = False
    is_required: bool = False
    doc_str : str = None
    units: str = 'meters, or (lon, lat) as  decimal degrees if hindcast in (lon, lat) '
    one_or_more_points: bool = False
    single_cord: bool = False
    is3D: bool = False
    min: float = None
    max: float = None

    def check_value(self, key, value, msg_logger,   caller):

        msg = f'Parameter "{key}"'

        if type(value) not in [list, np.ndarray]:
            msg_logger.msg(f'{msg}, expected param of type list or numpy array got type {type(value)}',
                           error=True, caller=caller)
            return None

        # attempt array conversion
        try:
            value = np.asarray(value)
        except Exception as e:
            msg_logger.msg(f'{msg}, coordinates must be numpy array or a list convertible to a numpy array ',
                           hint = f'got values {str(value)}',caller = caller, error=True, exception=e)


        # now have an array
        if not np.issubdtype(value.dtype, np.integer) and not np.issubdtype(value.dtype, np.floating):
            msg_logger.msg(f'{msg}, coordinates must only contain floats or ints, got type "{str(value.dtype)}" ',
                           hint=f'got values {str(value)}',caller = caller, error=True)
            return None

        # make int float
        value= value.astype(np.float64)

        # if one or more expected make 1 by n
        if self.one_or_more_points and value.ndim==1:
            value= value.reshape((1,-1))
            self.single_cord = False

        # now have double array, so check shape
        if self.single_cord:
            # only expecting 2 or 3 cord values
            if value.shape[0] < 2 or value.shape[0] > 3 :
                msg_logger.msg(f'{msg},, expecting coordinates with only 2 or 3 values',
                               hint=f'got values {str(value)}', error=True)

            if not self.is3D and value.shape[0] == 3:
                msg_logger.msg(f'{msg}, expecting coordinates as 2D pair of values',
                               hint=f'got values {str(value)}', error=True)
            return value

        # must be a vector of coords and expect an N by 2 or 3 array
        if value.ndim == 1:
                msg_logger.msg(f'expecting N by 2 or 3 array, eg. [[2.4,4.5],[6.2,7.8],[6.6,9.]]',
                        hint=f'got values {str(value)}', error=True)
                return None

        if value.shape[1] < 2 or value.shape[1] > 3:
            msg_logger.msg(f'Expected and  vector N by 2 or 3 list or numpy array of coordinate pairs or triples, eg [[ 34., 56.]], ',
                   hint =f'got size "{str(value.shape)}"', error=True)
            return None

        #check min max
        if self.min is not None and np.any(value< self.min):
            msg_logger.msg(f'{msg}, value {str(value)} must  be greater than {str(self.min)}', caller=caller, error=True)
        if self.max is not None and np.any(value > self.max):
            msg_logger.msg(f'{msg}, value {str(value)} must  be less than {str(self.max)}', caller=caller, error=True)

        return value

# specialised checkers for hindcast variable maps, where there may be more than one option in map
class ReaderMapAlternativesChecker(object):
    # checks maps, if no user value given seeks map amongst available alternatives in file
    # used in  field, dimension and grid  maps to hindcast file variables
    # requires manual/external of class  code to check against alteratices
    # if user value/map given, then this is assuming this is correct and does not look at alternatives
    def __init__(self,alternatives,data_type=str, doc_str :str =None):

        if type(alternatives) == data_type:
            # if not a list by datatype then convert  to list
            alternatives=[alternatives]

        self.alternatives=alternatives
        self.data_type = data_type
        self.doc_str = doc_str

    def check_value(self, key, value, msg_logger, caller):
        if type(value) != self.data_type:
            msg_logger.msg(f'Parameter {key} must be type {self.data_type}, got value {str(value)} of type {str(type(value))}', caller=caller, error = True,
                       hint=f'Given key values are,  {key} = {str(value)}')
        return value

    def get_value(self, key, user_param, msg_logger, caller):

        if user_param is None:
            # if no user value/map given, then return None as a flag to look at alternatives
            return None
        else:
            # check the user given value

            return self.check_value(key, user_param, msg_logger, caller)


    def choose_alternative(self,available):
        if type(available) == dict: available = list(available.keys())

        for a in self.alternatives:
              if a in available:
                return a
        return  None

    def get_default(self):
        return [] if self.alternatives is None else self.alternatives

class ReaderListMapAlternativesChecker(ReaderMapAlternativesChecker):

    def __init__(self,alternatives,data_type=str, doc_str :str =None):

        if type(alternatives) != list:
            basic_util.CodingError(f'ParameterListMapAlternativesChecker: map must be a list or strings or lists of strings got=   {str(alternatives)} in {self}')

        for n  in range(len(alternatives)):
            if type(alternatives[n]) != list: alternatives[n]=[alternatives[n]]

        self.alternatives=alternatives
        self.data_type = data_type
        self.doc_str = doc_str

    def get_value(self, key, user_param, msg_logger, caller):

        if user_param is None:
            # if no user value/map given, then return None as a flag to look at alternative
            return None
        else:
            # check the user given value
            return self.check_value(key, user_param, msg_logger, caller)

    def check_value(self, key, values, msg_logger, caller):
        if type(values) != list:
            msg_logger.msg(f'Parameter {key} must be type list, got type {str(type(values))}', caller=caller,
                           error=True,
                           hint=f'Given key values are,  {key} = {str(values)}')
        # check all have required data type
        for v in values:
            if type(v) == self.data_type: continue
            msg_logger.msg(f'Parameter {key} must be type {self.data_type}, got type {str(type(v))}', caller=caller, error = True,
                           hint=f'Given key values are,  {key} = {str(values)}')
        return values

    def choose_alternative(self, available):
        if type(available) == dict: available = list(available.keys())
        result = []
        for a1 in self.alternatives:
            for a in a1:
                result.append(a if a in available else None)

        return result


# todo add ListOfParameterDictionaries case for polygon lists etc




