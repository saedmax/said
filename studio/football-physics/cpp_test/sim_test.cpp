// Runs the C++ core on the same scenarios as the Python reference and prints
// the final states; compare_cpp_python.py checks they match.
#include "ue_shim.h"
#include "../FootballBallPhysics/Source/FootballBallPhysics/Public/FootballBallSim.h"
#include "../FootballBallPhysics/Source/FootballBallPhysics/Private/FootballBallSim.cpp"
#include <cstdio>
#include <cmath>
static void out(const char*n,const FFootballBallSim&s){
  printf("%s %.9f %.9f %.9f %.9f %.9f %.9f %.9f %.9f %.9f %d %d\n",n,s.State.P.X,s.State.P.Y,s.State.P.Z,
    s.State.V.X,s.State.V.Y,s.State.V.Z,s.State.W.X,s.State.W.Y,s.State.W.Z,s.Contacts.Num(),(int)s.State.bAsleep);}
static TArray<FFBCapsule> torso(){TArray<FFBCapsule> c;FFBCapsule k;k.A=FVector(0,0,1);k.B=FVector(0,0,1.45);k.Radius=.17;k.Part=EFBPart::Body;k.Owner=7;c.Add(k);return c;}
int main(){
  const double dt=1.0/60;TArray<FFBCapsule> none;
  { FFootballBallSim s; double a=25*M_PI/180; s.Kick(FVector(30*cos(a),0,30*sin(a)),FVector(0,-20,15)); for(int i=0;i<600;i++) s.Step(dt,none); out("shot",s);}
  { FFootballBallSim s; s.Kick(FVector(10,0,0),FVector(0,0,0)); for(int i=0;i<2400;i++) s.Step(dt,none); out("roll",s);}
  { FFootballBallSim s; s.State.P=FVector(0,0,2); for(int i=0;i<240;i++) s.Step(dt,none); out("drop",s);}
  { FFootballBallSim s; s.State.P=FVector(-1,0.22,1.2); s.State.V=FVector(15,0,0); auto c=torso(); for(int i=0;i<60;i++) s.Step(1.0/240,c); out("glance",s);}
  { FFootballBallSim s; s.State.P=FVector(-1,0,0.3); s.State.V=FVector(40,0,0); TArray<FFBCapsule> c; FFBCapsule k;k.A=FVector(0,0,.1);k.B=FVector(0,0,.5);k.Radius=.05;k.Part=EFBPart::Leg;c.Add(k); s.Step(1.0/30,c); s.Step(1.0/30,c); out("shin",s);}
  { FFootballBallSim s; s.State.bGrounded=true; s.KickWithFoot(FVector(18,3,2),FVector(-.09,-.06,0)); for(int i=0;i<90;i++) s.Step(dt,none); out("footkick",s);}
  return 0;}
