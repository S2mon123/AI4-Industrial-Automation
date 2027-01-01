using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio;
using ABB.Robotics.RobotStudio.Stations;
using PC = ABB.Robotics.Controllers;

namespace EngiAxis.RobotStudio
{
    internal static partial class Native
    {
        static PC.Controller pc;
        static PC.VirtualController localVc;
        static string validatedSignature, syncedSignature, validatedName, validatedRobotId;
        static bool ending;
        static Task<object> endingTask;
        static bool cancelRequested;
        static string lastRapidState = "unknown";
        static string[] validatedObstacles = new string[0];
        static List<object> samples = new List<object>();
        static System.Windows.Forms.Timer sampleTimer;
        static Stopwatch runWatch;
        static string runState = "idle", runReason = "", runPath, runId;
        static double timeoutSeconds = 120;
        static Mechanism runRobot;
        static RsToolData runTool;
        static RsWorkObject runWobj;
        static Matrix4 runWorldFromWobj;
        static Part ink;
        static Vector3? previousInk;
        static double[] lastTcp;
        static bool sampling;
        static bool renderInk;
        static double inkPlaneZMm;
        static int runStartSequence;
        static object[] runEvents = new object[0];
        static ABB.Robotics.RobotStudio.Stations.Forms.GraphicControl nativeView;
        static ABB.Robotics.RobotStudio.Environment.DocumentWindow nativeWindow;
    }
}
