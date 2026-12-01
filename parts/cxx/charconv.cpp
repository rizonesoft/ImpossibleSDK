// Floating-point std::to_chars (via pinned LLVM Ryu header) and std::__from_chars_floating_point
// (via SDK strtof/strtod with C++23 from_chars grammar) for ImpossibleCxx (D09 T01 §5).
#include <charconv>
#include <cerrno>
#include <cmath>
#include <cstdlib>
#include <cstring>

#include "include/to_chars_floating_point.h"

_LIBCPP_BEGIN_NAMESPACE_STD
_LIBCPP_BEGIN_EXPLICIT_ABI_ANNOTATIONS

to_chars_result to_chars(char* __first, char* __last, float __value) {
  return _Floating_to_chars<_Floating_to_chars_overload::_Plain>(__first, __last, __value, chars_format{}, 0);
}

to_chars_result to_chars(char* __first, char* __last, double __value) {
  return _Floating_to_chars<_Floating_to_chars_overload::_Plain>(__first, __last, __value, chars_format{}, 0);
}

to_chars_result to_chars(char* __first, char* __last, long double __value) {
  return _Floating_to_chars<_Floating_to_chars_overload::_Plain>(
      __first, __last, static_cast<double>(__value), chars_format{}, 0);
}

to_chars_result to_chars(char* __first, char* __last, float __value, chars_format __fmt) {
  return _Floating_to_chars<_Floating_to_chars_overload::_Format_only>(__first, __last, __value, __fmt, 0);
}

to_chars_result to_chars(char* __first, char* __last, double __value, chars_format __fmt) {
  return _Floating_to_chars<_Floating_to_chars_overload::_Format_only>(__first, __last, __value, __fmt, 0);
}

to_chars_result to_chars(char* __first, char* __last, long double __value, chars_format __fmt) {
  return _Floating_to_chars<_Floating_to_chars_overload::_Format_only>(
      __first, __last, static_cast<double>(__value), __fmt, 0);
}

to_chars_result to_chars(char* __first, char* __last, float __value, chars_format __fmt, int __precision) {
  return _Floating_to_chars<_Floating_to_chars_overload::_Format_precision>(__first, __last, __value, __fmt, __precision);
}

to_chars_result to_chars(char* __first, char* __last, double __value, chars_format __fmt, int __precision) {
  return _Floating_to_chars<_Floating_to_chars_overload::_Format_precision>(__first, __last, __value, __fmt, __precision);
}

to_chars_result to_chars(char* __first, char* __last, long double __value, chars_format __fmt, int __precision) {
  return _Floating_to_chars<_Floating_to_chars_overload::_Format_precision>(
      __first, __last, static_cast<double>(__value), __fmt, __precision);
}

namespace {

inline bool __im_is_hex(char c) {
  return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
}

inline char __im_lower(char c) {
  return (c >= 'A' && c <= 'Z') ? static_cast<char>(c - 'A' + 'a') : c;
}

inline bool __im_ci_prefix(const char* p, const char* last, const char* lit, size_t n) {
  if (static_cast<size_t>(last - p) < n) return false;
  for (size_t i = 0; i < n; ++i) {
    if (__im_lower(p[i]) != lit[i]) return false;
  }
  return true;
}

template <class _Fp>
_Fp __im_call_strto(const char* s, char** end);

template <>
float __im_call_strto<float>(const char* s, char** end) {
  return ::strtof(s, end);
}

template <>
double __im_call_strto<double>(const char* s, char** end) {
  return ::strtod(s, end);
}

} // namespace

template <class _Fp>
__from_chars_result<_Fp> __from_chars_floating_point(
    _LIBCPP_NOESCAPE const char* __first, _LIBCPP_NOESCAPE const char* __last, chars_format __fmt) {
  __from_chars_result<_Fp> __res{_Fp{}, 0, errc::invalid_argument};
  if (__first == __last) return __res;

  const char* __p = __first;
  bool __neg = false;
  if (*__p == '-') {
    __neg = true;
    ++__p;
    if (__p == __last) return __res;
  } else if (*__p == '+') {
    // C++ [charconv.from.chars] forbids a leading '+'.
    return __res;
  }

  // Case-insensitive inf / infinity / nan / nan(n-char-seq).
  if (__im_ci_prefix(__p, __last, "inf", 3)) {
    __p += 3;
    if (__im_ci_prefix(__p, __last, "inity", 5)) __p += 5;
    __res.__n = __p - __first;
    __res.__value = __neg ? -static_cast<_Fp>(__builtin_inf()) : static_cast<_Fp>(__builtin_inf());
    __res.__ec = errc{};
    return __res;
  }
  if (__im_ci_prefix(__p, __last, "nan", 3)) {
    __p += 3;
    if (__p != __last && *__p == '(') {
      const char* __q = __p + 1;
      while (__q != __last && *__q != ')') {
        char c = *__q;
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_')) break;
        ++__q;
      }
      if (__q != __last && *__q == ')') __p = __q + 1;
    }
    __res.__n = __p - __first;
    _Fp __q = static_cast<_Fp>(__builtin_nan(""));
    __res.__value = __neg ? -__q : __q;
    __res.__ec = errc{};
    return __res;
  }

  bool __hex = (__fmt == chars_format::hex);
  const char* __scan = __p;
  bool __any_digit = false;
  bool __seen_dot = false;
  while (__scan != __last) {
    char c = *__scan;
    if (c == '.' && !__seen_dot) {
      __seen_dot = true;
      ++__scan;
    } else if (__hex ? __im_is_hex(c) : (c >= '0' && c <= '9')) {
      __any_digit = true;
      ++__scan;
    } else {
      break;
    }
  }
  if (!__any_digit) return __res;

  bool __has_exp = false;
  bool __allow_exp = __hex || (__fmt == chars_format::scientific) || (__fmt == chars_format::general);
  char __exp_lo = __hex ? 'p' : 'e';
  char __exp_hi = __hex ? 'P' : 'E';
  if (__allow_exp && __scan != __last && (*__scan == __exp_lo || *__scan == __exp_hi)) {
    const char* __ep = __scan + 1;
    if (__ep != __last && (*__ep == '+' || *__ep == '-')) ++__ep;
    const char* __ed = __ep;
    while (__ed != __last && *__ed >= '0' && *__ed <= '9') ++__ed;
    if (__ed != __ep) {
      __has_exp = true;
      __scan = __ed;
    }
  }
  if (__fmt == chars_format::scientific && !__has_exp) return __res;

  // Copy bounded token into a NUL-terminated buffer (prefixing "0x" for hex format) and parse via SDK strto*.
  size_t __tok_len = static_cast<size_t>(__scan - __first);
  size_t __extra = __hex ? 2u : 0u;
  char __stack_buf[128];
  char* __buf = (__tok_len + __extra + 1u <= sizeof(__stack_buf))
      ? __stack_buf
      : static_cast<char*>(::malloc(__tok_len + __extra + 1u));
  if (!__buf) {
    __res.__ec = errc::not_enough_memory;
    return __res;
  }
  size_t __pos = 0;
  if (__hex) {
    if (__neg) __buf[__pos++] = '-';
    __buf[__pos++] = '0';
    __buf[__pos++] = 'x';
    size_t __body_off = __neg ? 1u : 0u;
    ::memcpy(__buf + __pos, __first + __body_off, __tok_len - __body_off);
    __pos += __tok_len - __body_off;
  } else {
    ::memcpy(__buf, __first, __tok_len);
    __pos = __tok_len;
  }
  __buf[__pos] = '\0';

  errno = 0;
  char* __end = nullptr;
  _Fp __val = __im_call_strto<_Fp>(__buf, &__end);
  int __err = errno;
  if (__buf != __stack_buf) ::free(__buf);

  __res.__n = __scan - __first;
  if (__err == ERANGE && (__val == _Fp(0) || __builtin_isinf(__val))) {
    __res.__ec = errc::result_out_of_range;
    return __res;
  }
  __res.__value = __val;
  __res.__ec = errc{};
  return __res;
}

template __from_chars_result<float> __from_chars_floating_point(
    _LIBCPP_NOESCAPE const char* __first, _LIBCPP_NOESCAPE const char* __last, chars_format __fmt);

template __from_chars_result<double> __from_chars_floating_point(
    _LIBCPP_NOESCAPE const char* __first, _LIBCPP_NOESCAPE const char* __last, chars_format __fmt);

_LIBCPP_END_EXPLICIT_ABI_ANNOTATIONS
_LIBCPP_END_NAMESPACE_STD
