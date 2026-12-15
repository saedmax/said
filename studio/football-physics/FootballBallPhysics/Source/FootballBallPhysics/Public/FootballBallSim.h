// Football ball simulation core. SI units (m, s, kg, rad/s), Z up.
// Line-for-line port of ballphys.py (the reference model with tests).
// Plain C++ on top of FVector/FMath/TArray so it can be unit-tested outside the engine
// (see cpp_test/ue_shim.h). UFootballBallComponent converts to/from centimetres.
#pragma once

#ifndef FB_STANDALONE
#include "CoreMinimal.h"
#endif

enum class EFBPart : uint8 { Ground, Foot, Leg, Body, Head, Arm, Post, Net, Wall };

struct FFBMaterial
{
	double Restitution = 0.5;
	double Friction = 0.4;
};

FOOTBALLBALLPHYSICS_API FFBMaterial FBPartMaterial(EFBPart Part);

struct FFBParams
{
	double Mass = 0.43;             // kg
	double Radius = 0.11;           // m
	double Gravity = 9.81;
	double AirDensity = 1.2;
	double CdLow = 0.45;            // below drag crisis
	double CdHigh = 0.25;           // above drag crisis
	double CrisisV0 = 10.0;         // m/s
	double CrisisV1 = 14.0;         // m/s
	double MagnusK = 1.0;           // CL = K * S
	double MagnusClMax = 0.35;
	double SpinTauAir = 7.0;        // s
	double GroundELow = 0.70;
	double GroundEHigh = 0.50;
	double GroundEV = 20.0;
	double GroundMu = 0.55;         // skidding on the ground
	double GroundImpactMu = 0.85;   // during a bounce (grass ploughing)
	double RollingMu = 0.08;
	double RollingLin = 0.10;       // 1/s
	double SpinZTauGround = 0.6;    // s
	double BounceMinV = 0.6;        // m/s
	double SleepV = 0.03;           // m/s
	double MaxTravel = 0.04;        // m per substep
	int32 MaxSubsteps = 64;

	double Area() const { return 3.14159265358979323846 * Radius * Radius; }
	double Inertia() const { return (2.0 / 3.0) * Mass * Radius * Radius; }
};

struct FFBCapsule
{
	FVector A = FVector(0, 0, 0);
	FVector B = FVector(0, 0, 0);
	double Radius = 0.1;
	EFBPart Part = EFBPart::Body;
	int32 Owner = -1;
	FVector VA = FVector(0, 0, 0);  // velocity of end A, m/s
	FVector VB = FVector(0, 0, 0);
	double InvMass = 0.0;           // 0 = immovable
};

struct FFBState
{
	FVector P = FVector(0, 0, 0.11);
	FVector V = FVector(0, 0, 0);
	FVector W = FVector(0, 0, 0);   // rad/s
	bool bGrounded = false;
	bool bAsleep = false;
};

struct FFBContact
{
	double Time = 0.0;
	EFBPart Part = EFBPart::Ground;
	int32 Owner = -1;
	FVector Point = FVector(0, 0, 0);
	FVector Normal = FVector(0, 0, 1);
	double Impulse = 0.0;           // N*s
	double SpeedIn = 0.0;
	double SpeedOut = 0.0;
};

class FOOTBALLBALLPHYSICS_API FFootballBallSim
{
public:
	FFBParams Params;
	FFBState State;
	double Time = 0.0;
	double GroundZ = 0.0;
	TArray<FFBContact> Contacts;    // appended; the owner drains it
	bool bDrag = true;
	bool bMagnus = true;

	void Kick(const FVector& Velocity, const FVector& Spin);
	FFBContact KickWithFoot(const FVector& FootVel, const FVector& HitOffset, double FootMass = 1.5);
	void Step(double Dt, const TArray<FFBCapsule>& Capsules);
	void Predict(double Seconds, double Dt, TArray<FVector>& OutPoints) const;

	// Contact against any surface (used for world geometry: posts, net, boards).
	// N points from the surface to the ball centre. Returns normal impulse.
	double ResolveSurface(const FVector& N, const FVector& SurfaceVel, const FFBMaterial& Mat, double OtherInvMass = 0.0);

	// exposed for tests
	FVector AirAccel(const FVector& V, const FVector& W) const;
	double DragCoefficient(double Speed) const;
	static double ResolveContact(FVector& V, FVector& W, const FVector& N, const FVector& SurfV,
		const FFBMaterial& Mat, const FFBParams& P, double OtherInvMass = 0.0);

private:
	void Substep(double H, const TArray<FFBCapsule>& Caps);
	void Rolling(FVector& V, FVector& W, double H) const;
	bool CapsuleNear(const TArray<FFBCapsule>& Caps) const;
	struct FCooldown { int32 Owner; EFBPart Part; double Time; };
	TArray<FCooldown> Cooldowns;
	double& CooldownFor(int32 Owner, EFBPart Part);
};
