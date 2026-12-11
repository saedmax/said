// Minimal stand-ins for the UE types used by FootballBallSim, so the core
// compiles and is tested with a plain C++ compiler (no engine needed).
#pragma once
#include <cmath>
#include <cstdint>
#include <vector>
#include <algorithm>
#define FB_STANDALONE 1
#define FORCEINLINE inline
#define FOOTBALLBALLPHYSICS_API
typedef int32_t int32; typedef uint8_t uint8;
struct FVector {
  double X=0,Y=0,Z=0;
  FVector() {}
  FVector(double x,double y,double z):X(x),Y(y),Z(z){}
  FVector operator+(const FVector&o)const{return {X+o.X,Y+o.Y,Z+o.Z};}
  FVector operator-(const FVector&o)const{return {X-o.X,Y-o.Y,Z-o.Z};}
  FVector operator*(double s)const{return {X*s,Y*s,Z*s};}
  FVector operator/(double s)const{return {X/s,Y/s,Z/s};}
  FVector&operator+=(const FVector&o){X+=o.X;Y+=o.Y;Z+=o.Z;return *this;}
  FVector&operator*=(double s){X*=s;Y*=s;Z*=s;return *this;}
  double Size()const{return std::sqrt(X*X+Y*Y+Z*Z);}
  bool IsNearlyZero(double t=1e-4)const{return std::fabs(X)<=t&&std::fabs(Y)<=t&&std::fabs(Z)<=t;}
  static double DotProduct(const FVector&a,const FVector&b){return a.X*b.X+a.Y*b.Y+a.Z*b.Z;}
  static FVector CrossProduct(const FVector&a,const FVector&b){return {a.Y*b.Z-a.Z*b.Y,a.Z*b.X-a.X*b.Z,a.X*b.Y-a.Y*b.X};}
};
struct FMath {
  template<class T> static T Clamp(T x,T lo,T hi){return x<lo?lo:x>hi?hi:x;}
  template<class T> static T Min(T a,T b){return a<b?a:b;}
  template<class T> static T Max(T a,T b){return a>b?a:b;}
  static double Exp(double x){return std::exp(x);}
  static double Sqrt(double x){return std::sqrt(x);}
  static int32 CeilToInt(double x){return (int32)std::ceil(x);}
};
template<class T> struct TArray {
  std::vector<T> D;
  void Add(const T&v){D.push_back(v);}
  int32 Num()const{return (int32)D.size();}
  void Reset(){D.clear();}
  T&operator[](int32 i){return D[i];}
  const T&operator[](int32 i)const{return D[i];}
};
